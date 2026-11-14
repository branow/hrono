"""Which topics an insights pass would review, and what the passes would cost.

Insights is a step where a strong model reviews a big area of a tree and its
findings are written into the area's brief. This module is the part that
decides WHERE: the characters of briefs under a topic that no pass has covered
(the counter), the topics that reach the tree's threshold, and the price of
those passes. Running a pass is not here.

The counter is derived from the stored briefs and the pass rows
(`insights_passes`), never kept: a stored number drifts when a brief is edited
by hand, reverted or undone. A brief is COVERED for a topic when it was
written no later than a pass on that topic or on any topic between them; a pass
on a child therefore takes its whole subtree out of the parent's count, and a
brief rewritten after the pass counts again. The topic's own brief is not
counted: the counter is what a pass on the topic would newly read below it.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass

from hrono import naming
from hrono.registry import store
from hrono.registry.collections.trees import INSIGHTS_THRESHOLD
from hrono.summarize.resolve import INSIGHTS_ROLE, NO_INSIGHTS_MODEL

# Measured on Opus at API prices on a 36-topic unit: $2.43 a review (the
# spread over tries was $1.79-$3.25) and $0.39 for the extend call that
# writes the findings into the brief (`dev/research/insights-recipe.md`).
REVIEW_USD = 2.43
EXTEND_USD = 0.39

# Sorts after every real timestamp: a pass planned but not yet run.
_PLANNED = "9999"


@dataclass(frozen=True)
class Pass:
    node: int
    level: int
    characters: int


@dataclass(frozen=True)
class Plan:
    """The passes a tree's next build would run, and what they cost."""

    on: bool
    threshold: int
    passes: tuple[Pass, ...]
    names: dict[int, str]
    usd: float
    basis: str
    note: str | None
    subscription: bool = False  # the cost is an estimate, not spend


def plan_for(
    conn: sqlite3.Connection,
    tree: str,
    on: bool,
    threshold: int,
) -> Plan:
    """The passes for a tree with insights ``on`` at ``threshold``."""
    if not on:
        return Plan(on, threshold, (), {}, 0.0, "insights are off", None)
    passes = passes_for(conn, tree, threshold)
    names = naming.names(conn, [one.node for one in passes])
    usd, basis, note, subscription = _cost(conn, len(passes))
    return Plan(on, threshold, passes, names, usd, basis, note, subscription)


def passes_for(
    conn: sqlite3.Connection, tree: str, threshold: int
) -> tuple[Pass, ...]:
    """The topics that would get a pass, lowest level first.

    Walks up level by level as a build does: a topic that reaches the
    threshold is reviewed, its subtree then counts for nothing above it. The
    root (the top level) is reviewed when it never was or when something
    under it is unreviewed, and a reviewed topic again when its brief is
    written again (by a pass on a part of it, too).
    """
    return _walk(_Tree(conn, tree), threshold)


def _walk(tops: _Tree, threshold: int) -> tuple[Pass, ...]:
    if not tops.top:
        return ()
    found: list[Pass] = []
    for level in range(1, tops.top + 1):
        for one in tops.due(level, threshold, root=True):
            found.append(one)
            tops.planned.add(one.node)
    return tuple(found)


def after_rewrite(
    conn: sqlite3.Connection, tree: str, rewritten: Iterable[int]
) -> tuple[Pass, ...]:
    """The passes a sync would run if it wrote the briefs of ``rewritten``
    again: the most the rewrite can start. A brief written after a pass counts
    again for the topics above it, and a reviewed topic whose brief is written
    again is reviewed again, as ``pending`` counts them.

    None when insights is off for the tree or no model has the role.
    """
    row = store.get(conn, "trees", tree)
    config = _config(row) if row is not None else {}
    if not config.get("insights") or not _models(conn):
        return ()
    tops = _Tree(conn, tree)
    for node in rewritten:
        if node in tops.brief:
            tops.brief[node] = (tops.brief[node][0], _PLANNED)
    return _walk(
        tops, int(config.get("insights_threshold") or INSIGHTS_THRESHOLD)
    )


def pending(conn: sqlite3.Connection, tree: str) -> tuple[Pass, ...]:
    """The passes ``settle`` would run now: the tree's SAVED settings.

    None when insights is off for the tree, when no model has the role (a
    review could not run), or when nothing is due.
    """
    row = store.get(conn, "trees", tree)
    config = _config(row) if row is not None else {}
    if not config.get("insights") or not _models(conn):
        return ()
    threshold = int(config.get("insights_threshold") or INSIGHTS_THRESHOLD)
    return passes_for(conn, tree, threshold)


def due(
    conn: sqlite3.Connection, tree: str, level: int, threshold: int, root: bool
) -> tuple[Pass, ...]:
    """The topics of one level that a pass should review now.

    Read fresh from the stored passes each time, so a build that has just
    run a level's passes sees what they covered. ``root`` says the top level
    is final, so its topic is held to the root's rule.
    """
    return tuple(_Tree(conn, tree).due(level, threshold, root))


def unreviewed(conn: sqlite3.Connection, tree: str) -> dict[int, int]:
    """Characters of unreviewed brief below each topic of the tree."""
    held = _Tree(conn, tree)
    return {node: held.unreviewed(node) for node in held.level}


class _Tree:
    """A tree's shape, briefs and passes, read once."""

    def __init__(self, conn: sqlite3.Connection, tree: str) -> None:
        self.level = {
            int(r["id"]): int(r["level"])
            for r in conn.execute(
                "SELECT id, level FROM nodes WHERE tree = ?", (tree,)
            )
        }
        self.top = max(self.level.values(), default=0)
        self.children: dict[int, list[int]] = {}
        for r in conn.execute(
            "SELECT c.parent_id, c.child_id FROM node_children c "
            "JOIN nodes n ON n.id = c.parent_id WHERE n.tree = ?",
            (tree,),
        ):
            self.children.setdefault(int(r["parent_id"]), []).append(
                int(r["child_id"])
            )
        self.brief = {
            int(r["node_id"]): (int(r["size"]), str(r["created_at"]))
            for r in conn.execute(
                "SELECT b.node_id, length(b.text) AS size, b.created_at "
                "FROM briefs b JOIN nodes n ON n.id = b.node_id "
                "WHERE n.tree = ?",
                (tree,),
            )
        }
        self.passed = {
            int(r["node_id"]): str(r["at"])
            for r in conn.execute(
                "SELECT p.node_id, MAX(p.passed_at) AS at "
                "FROM insights_passes p JOIN nodes n ON n.id = p.node_id "
                "WHERE n.tree = ? GROUP BY p.node_id",
                (tree,),
            )
        }
        self.planned: set[int] = set()

    def at(self, level: int) -> list[int]:
        return sorted(n for n, lv in self.level.items() if lv == level)

    def due(self, level: int, threshold: int, root: bool) -> list[Pass]:
        found = []
        for node in self.at(level):
            counted = self.unreviewed(node)
            first = root and level == self.top
            if (
                counted >= threshold
                or self._rewritten(node)
                or (first and (counted > 0 or node not in self.passed))
            ):
                found.append(Pass(node, level, counted))
        return found

    def _rewritten(self, node: int) -> bool:
        """A reviewed brief written again since its pass, or about to be.

        A pass below a reviewed topic briefs that topic again from the
        extended brief, which drops what its own pass wrote in; so it is
        reviewed again, and the dry run counts it when a part is planned.
        """
        if node not in self.passed:
            return False
        written = self.brief.get(node, (0, ""))[1]
        return written > self.passed[node] or any(
            child in self.planned for child in self.children.get(node, ())
        )

    def unreviewed(self, node: int) -> int:
        return self._below(node, self._passed(node), {node})

    def _passed(self, node: int) -> str:
        if node in self.planned:
            return _PLANNED
        return self.passed.get(node, "")

    def _below(self, node: int, covered: str, seen: set[int]) -> int:
        total = 0
        for child in self.children.get(node, ()):
            if child in seen:
                continue
            seen.add(child)
            cut = max(covered, self._passed(child))
            size, written = self.brief.get(child, (0, ""))
            total += size if written > cut else 0
            total += self._below(child, cut, seen)
        return total


def _cost(
    conn: sqlite3.Connection, count: int
) -> tuple[float, str, str | None, bool]:
    """Dollars, what they rest on, a note when no pass could run, and whether
    the model is on a subscription (so the dollars are an estimate)."""
    usd = round(count * (REVIEW_USD + EXTEND_USD), 2)
    basis = (
        f"${REVIEW_USD} a review and ${EXTEND_USD} to extend the brief, "
        "measured on Opus at API prices"
    )
    models = _models(conn)
    if not models:
        return (
            usd,
            basis,
            NO_INSIGHTS_MODEL,
            False,
        )
    provider = _provider(conn, str(models[0].get("connection")))
    subscription = provider == "claude-code"
    if subscription:
        basis += (
            "; a subscription is not billed per token, so this is an "
            "estimate of what the API would charge"
        )
    return usd, basis, None, subscription


def _models(conn: sqlite3.Connection) -> list[dict[str, object]]:
    return [
        _config(row)
        for row in store.list_all(conn, "models")
        if _config(row).get("role") == INSIGHTS_ROLE
    ]


def _config(row: sqlite3.Row) -> dict[str, object]:
    return dict(json.loads(row["config"]))


def _provider(conn: sqlite3.Connection, connection: str) -> str | None:
    row = store.get(conn, "connections", connection)
    if row is None:
        return None
    return str(_config(row).get("provider"))
