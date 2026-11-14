"""What the next sync will rewrite, said before it runs.

A tree built by an older hrono is, to the new one, a tree whose briefs were
written by another prompt and whose sections sit where their raw text put them,
not their condensations. Nothing in it is wrong or flagged, and the first sync
rewrites a great deal of it, one time, at the admin's cost. This reads the same
facts that sync reads (the prompt and model it will write with, the vectors it
will place by) and counts the briefs it will write again, so the Home page and
Health can say so, and what it costs, before the button is pressed.

The answer takes seconds on a big tree (the section pass runs on copies), so
the worker works it out, when the server starts and when a tree changes, and
keeps it in ``tree_upgrade`` under a hash of what it was worked out from
(``fingerprint``). The pages read that copy and say "checking" until it is
there; they never work it out themselves.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
import weakref
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from hrono import pins
from hrono.cluster import monitor, repair
from hrono.cluster import store as cluster_store
from hrono.cluster.blend import condense_model
from hrono.cluster.repair import MAX_CAP
from hrono.db.database import Database
from hrono.embed.model import resolve_embedding_model
from hrono.errors import AppError, DomainError
from hrono.ingest.identity import content_hash
from hrono.llm.client import LLMError
from hrono.onboarding.estimate import insights_stage, provider_of, upstream_of
from hrono.registry import impact
from hrono.registry.collections.trees import looks_up
from hrono.summarize import insights, lookup
from hrono.summarize.resolve import (
    model_fingerprint,
    resolve_prompt,
    resolve_text_model,
    template_hash,
)
from hrono.usage.prices import from_config, price_for
from hrono.usage.rollup import SUBSCRIPTION

PROMPT = "prompt"
MODEL = "model"
# a topic that splits becomes at least two
SPLIT_INTO = 2
# the judge reads each changed topic with a panel of three that stops once two
# agree (22 calls for 11 topics on the webERP copy); a brief is asked for up
# to three times (25 calls for 11 topics there, fake text that failed its check)
JUDGE_LEAST, JUDGE_MOST = 2, 3
BRIEF_TRIES = 3
# a pass reviews a topic, then writes the findings into its brief
INSIGHTS_CALLS = 2
# a verdict is one word (propagate._JUDGE_MAX_TOKENS)
JUDGE_OUT = 16
_logger = logging.getLogger("hrono.upgrade")
_STOP_WAIT = 2.0  # seconds the keeper gets to end on shutdown
# Part of the state a kept answer is worked out from: raise it when ``plan``
# counts something it did not, so a stored answer from before is not shown.
RULES = 1


@dataclass(frozen=True)
class Older:
    """A brief the next sync writes again, and why."""

    node_id: int
    level: int
    why: str  # PROMPT or MODEL


@dataclass(frozen=True)
class Plan:
    older: tuple[Older, ...]
    # sections whose condensation has no vector yet: placed by it from the
    # next sync on, so topics over the size cap split and sections move
    moving: int
    calls: int
    tokens: dict[str, int] | None
    usd: float | None
    # "subscription" (an estimate, never spend), "metered", or "" with no price
    billing: str
    # sections the section pass would move; ``calls`` and ``usd`` are then the
    # most the verdicts can cost and ``calls_low``, ``usd_low`` the least (every
    # verdict "none": the judge reads each topic and nothing is rewritten)
    owed: int = 0
    calls_low: int | None = None
    usd_low: float | None = None

    def __bool__(self) -> bool:
        return bool(self.older or self.moving or self.owed)


def plan(conn: sqlite3.Connection, tree: str) -> Plan:
    """What the next sync would rewrite in ``tree``, if nothing else changed."""
    older = _older(conn, tree)
    moving = moving_sections(conn, tree)
    leaves = sum(1 for one in older if one.level == 0)
    upper = len(older) - leaves
    above: set[int] = set()
    if moving:
        split, above = _splits(conn, tree)
        # a topic that splits is briefed as its halves, never as itself:
        # the sync splits before it writes a brief
        leaves -= sum(1 for one in older if one.node_id in split)
        leaves += SPLIT_INTO * len(split)
        # a topic above a split that is also older is one call, not two
        upper += len(above - {one.node_id for one in older})
    elif older:
        # the sync keeps this baseline, so repair migrates the sections of a
        # topic whose misfit rate or forced members say so, and the topic is
        # briefed again (25 calls said, 28 made, on the flask bench copy)
        leaves += _migrating(conn, tree, {one.node_id for one in older})
        owed = _owed(conn, tree)
        if owed is not None and owed.sections:
            return _owed_plan(conn, tree, owed, older, leaves, upper)
    else:
        owed = _owed(conn, tree)
        if owed is not None and owed.sections:
            return _owed_plan(conn, tree, owed)
    # the briefs the sync writes again, for the passes that may follow them
    rewritten = {one.node_id for one in older} | above
    rewritten |= _ancestors(conn, rewritten)
    return _priced(conn, tree, older, moving, leaves, upper, rewritten)


def _owed(conn: sqlite3.Connection, tree: str) -> repair.Owed | None:
    """The section moves the next sync owes a tree with nothing else to write.

    A tree stored by older code carries sections the section pass would move
    (misfits no sync has measured, or measured before the code changed), and
    the first sync moves them and judges, briefs and reviews the topics they
    touch. Decided by the sync's own pass on copies (``repair.owed_moves``), no
    model call.
    """
    try:
        resolve_text_model(conn, {}, "judge")
        model = str(resolve_embedding_model(conn, {})["name"])
    except (AppError, DomainError, LLMError):
        return None  # nothing could be written, so nothing is owed
    baseline = monitor.baseline(conn, tree)
    measure = baseline is None or not monitor.in_topic_space(conn, tree)
    return repair.owed_moves(conn, tree, model, measure=measure)


def fingerprint(conn: sqlite3.Connection, tree: str) -> str:
    """A hash of what ``plan`` reads, from a few cheap aggregates.

    The members, misfit rates and briefs of the tree, its batch and baseline
    row, its pins, every registry row (prompts, models, prices, the tree's own
    settings), and how many vectors, condensations and brief or judge calls
    exist. A sync, an edit, a pin or a settings change moves one of them.
    """
    one = conn.execute
    held = one(
        "SELECT COUNT(*) AS n, TOTAL(m.node_id * 100003 + m.section_id) AS h "
        "FROM node_members m JOIN nodes n ON n.id = m.node_id "
        "WHERE n.tree = ?",
        (tree,),
    ).fetchone()
    parts: list[object] = [
        RULES,
        tuple(held),
        tuple(
            one(
                "SELECT COUNT(*), TOTAL(misfits) FROM misfit WHERE tree = ?",
                (tree,),
            ).fetchone()
        ),
        tuple(
            tuple(row)
            for row in one(
                "SELECT n.id, n.level, b.prompt_hash, b.model_name, "
                "b.model_fingerprint, b.input_tokens, b.output_tokens "
                "FROM nodes n LEFT JOIN briefs b ON b.node_id = n.id "
                "WHERE n.tree = ? ORDER BY n.id",
                (tree,),
            )
        ),
        tuple(
            one(
                "SELECT batch, drift, baseline, topic_space FROM tree_batch "
                "WHERE tree = ?",
                (tree,),
            ).fetchone()
            or ()
        ),
        tuple(
            tuple(row)
            for row in one(
                "SELECT kind, target_id, anchor_id FROM pins ORDER BY 1, 2"
            )
        ),
        tuple(
            tuple(row)
            for row in one(
                "SELECT collection, name, content_hash, updated_at, "
                "is_default FROM registry ORDER BY 1, 2"
            )
        ),
        tuple(one("SELECT COUNT(*) FROM embeddings").fetchone()),
        tuple(one("SELECT COUNT(*) FROM condensations").fetchone()),
        # the price reads the ledger of the stages it prices, not asks
        tuple(
            one(
                "SELECT COUNT(*), MAX(rowid) FROM llm_calls "
                "WHERE role IN ('brief', 'brief-upper', 'judge')"
            ).fetchone()
        ),
    ]
    return hashlib.sha256(repr(parts).encode()).hexdigest()


def _migrating(conn: sqlite3.Connection, tree: str, counted: set[int]) -> int:
    """Topics not already counted that repair would shed sections from."""
    return sum(
        1
        for node in repair.leaves(conn, tree)
        if node not in counted
        and 2 <= cluster_store.member_count(conn, node) <= MAX_CAP
        and repair.needs_migrate(conn, tree, node)
    )


def _older(conn: sqlite3.Connection, tree: str) -> tuple[Older, ...]:
    standing: dict[bool, tuple[str, str, str]] = {}
    try:
        for leaf, role in ((True, "brief"), (False, "brief-upper")):
            model = resolve_text_model(conn, {}, role)
            _, template = resolve_prompt(conn, role)
            if leaf and looks_up(conn, tree):
                template += lookup.INSTRUCTION
            standing[leaf] = (
                template_hash(template),
                str(model["name"]),
                model_fingerprint(model),
            )
    except LLMError:
        return ()  # no model to write with: a sync could not rewrite anything
    held = pins.pinned(conn, pins.BRIEF)
    found = []
    for row in conn.execute(
        "SELECT n.id AS id, n.level AS level, b.prompt_hash AS hash, "
        "b.model_name AS model, b.model_fingerprint AS fingerprint "
        "FROM briefs b JOIN nodes n ON n.id = b.node_id "
        "WHERE n.tree = ? ORDER BY n.level, n.id",
        (tree,),
    ):
        node = int(row["id"])
        if node in held:
            continue
        prompt, model, fingerprint = standing[int(row["level"]) == 0]
        if row["hash"] != prompt:
            found.append(Older(node, int(row["level"]), PROMPT))
        elif row["model"] != model or (
            row["fingerprint"] is not None and row["fingerprint"] != fingerprint
        ):
            found.append(Older(node, int(row["level"]), MODEL))
    return tuple(found)


def moving_sections(conn: sqlite3.Connection, tree: str) -> int:
    """Sections in the tree whose condensation is not embedded yet."""
    condenser = condense_model(conn)
    if condenser is None:
        return 0
    try:
        model = str(resolve_embedding_model(conn, {})["name"])
    except (AppError, DomainError):
        return 0
    # one statement: a condensation is embedded under the hash of its text
    # (SQLite has no sha256, so the connection is lent one)
    conn.create_function("sha256", 1, _sha256, deterministic=True)
    row = conn.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT sha256(c.text) AS hash "
        "FROM condensations c WHERE c.model_name = ? AND c.content_hash IN "
        "(SELECT s.content_hash FROM sections s "
        "JOIN node_members m ON m.section_id = s.id "
        "JOIN nodes n ON n.id = m.node_id WHERE n.tree = ?)) t "
        "WHERE NOT EXISTS (SELECT 1 FROM embeddings e "
        "WHERE e.content_hash = t.hash AND e.model_name = ?)",
        (condenser, tree, model),
    ).fetchone()
    return int(row[0])


def _sha256(text: str) -> str:
    return content_hash(text.encode("utf-8"))


def _splits(conn: sqlite3.Connection, tree: str) -> tuple[list[int], set[int]]:
    """The bottom topics over the size cap, and every topic above them."""
    over = [
        int(row["id"])
        for row in conn.execute(
            "SELECT n.id AS id FROM nodes n JOIN node_members m "
            "ON m.node_id = n.id WHERE n.tree = ? AND n.level = 0 "
            "GROUP BY n.id HAVING COUNT(*) > ?",
            (tree, MAX_CAP),
        )
    ]
    return over, _ancestors(conn, over)


def _ancestors(conn: sqlite3.Connection, nodes: Iterable[int]) -> set[int]:
    """Every topic above any of ``nodes``."""
    above: set[int] = set()
    for node in nodes:
        parent = cluster_store.parent_of(conn, node)
        while parent is not None:
            above.add(parent)
            parent = cluster_store.parent_of(conn, parent)
    return above


def _priced(
    conn: sqlite3.Connection,
    tree: str,
    older: tuple[Older, ...],
    moving: int,
    leaves: int,
    upper: int,
    rewritten: set[int],
) -> Plan:
    """Tokens from what briefs here measured, money from the price table."""
    reviews = _reviews(conn, tree, rewritten)
    tokens, usd, billing = _cost(
        conn, tree, {"brief": leaves, "brief-upper": upper}, reviews
    )
    return Plan(older, moving, leaves + upper + reviews, tokens, usd, billing)


def _owed_plan(
    conn: sqlite3.Connection,
    tree: str,
    owed: repair.Owed,
    older: tuple[Older, ...] = (),
    leaves: int = 0,
    upper: int = 0,
) -> Plan:
    """What judging, and at most rewriting, the topics the moves touch costs,
    on top of the ``leaves`` and ``upper`` briefs already counted as older.

    The older briefs are written whatever the judge says, so they are in the
    low end too; a topic that is both older and touched is written once.
    """
    touched = len(owed.topics)
    counted = {one.node_id for one in older}
    above = _ancestors(conn, owed.topics)
    most = {
        "judge": JUDGE_MOST * touched,
        "brief": leaves + BRIEF_TRIES * len(owed.topics - counted),
        "brief-upper": upper + BRIEF_TRIES * len(above - counted),
    }
    least = {
        "judge": JUDGE_LEAST * touched,
        "brief": leaves,
        "brief-upper": upper,
    }
    rewritten = counted | owed.topics | above
    reviews = _reviews(conn, tree, rewritten | _ancestors(conn, rewritten))
    _, usd_low, _ = _cost(conn, tree, least)
    tokens, usd, billing = _cost(conn, tree, most, reviews)
    return Plan(
        older,
        0,
        sum(most.values()) + reviews,
        tokens,
        usd,
        billing,
        owed=owed.sections,
        calls_low=sum(least.values()),
        usd_low=usd_low if usd is not None else None,
    )


def _reviews(conn: sqlite3.Connection, tree: str, rewritten: set[int]) -> int:
    """The insights calls the briefs written again can start, at most: a pass
    for every topic the sync's own rule would review, each a review and a
    call that writes its findings in."""
    passes = insights.after_rewrite(conn, tree, rewritten)
    return INSIGHTS_CALLS * len(passes)


def _cost(
    conn: sqlite3.Connection,
    tree: str,
    calls: dict[str, int],
    reviews: int = 0,
) -> tuple[dict[str, int] | None, float | None, str]:
    """Tokens, money and who bills them, for ``calls`` by role, and
    ``reviews`` insights calls priced as a build prices them."""
    tokens: dict[str, int] | None = {"input": 0, "output": 0}
    usd: float | None = 0.0
    billing = ""
    for role, count in calls.items():
        if not count:
            continue
        made = _tokens(conn, tree, role, count)
        if made is None or tokens is None:
            tokens = None
        else:
            tokens = {k: tokens[k] + made[k] for k in tokens}
        try:
            model = resolve_text_model(conn, {}, role)
        except LLMError:
            usd = None
            continue
        price = price_for(upstream_of(conn, model), from_config(model))
        if price is None or made is None or usd is None:
            usd = None
        else:
            read, wrote = _cached(conn, tree, role, count)
            usd += price.cost(made["input"], made["output"], read, wrote)
            billing = _billing(billing, provider_of(conn, model))
    stage = insights_stage(conn, tree, reviews) if reviews else None
    if stage is not None:
        if tokens is not None:
            tokens = {
                "input": tokens["input"] + stage.input,
                "output": tokens["output"] + stage.output,
            }
        if stage.usd is None or usd is None:
            usd = None
        else:
            usd += stage.usd
            billing = _billing(billing, stage.provider)
    return tokens, usd, billing if usd else ""


def _tokens(
    conn: sqlite3.Connection, tree: str, role: str, count: int
) -> dict[str, int] | None:
    """What ``count`` calls of ``role`` read and write, from this tree."""
    levels = _levels(conn, tree)
    if role == "judge":
        # a judge reads the change and the stored brief: no more than the
        # brief's own input, so a bound
        one = impact.estimate(conn, tree, levels[:1], 1).tokens
        if one is None:
            return None
        return {"input": one["input"] * count, "output": JUDGE_OUT * count}
    wanted = levels[:1] if role == "brief" else levels[1:]
    return impact.estimate(conn, tree, wanted, count).tokens


def _cached(
    conn: sqlite3.Connection, tree: str, role: str, calls: int
) -> tuple[int, int]:
    """Cache reads and writes ``calls`` briefs would make, from the ledger.

    A brief's own row keeps only the uncached input; the cache tokens are
    most of what a call is billed for, so the mean of this tree's own ledger
    rows for the role stands in for them (the install's, while the tree has
    none: rows from before a run was tied to its tree).
    """
    for scoped in (True, False):
        row = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(c.cache_read_tokens), 0) AS r, "
            "COALESCE(SUM(c.cache_creation_tokens), 0) AS w FROM llm_calls c "
            "LEFT JOIN jobs j ON j.id = c.job_id WHERE c.role = ? AND c.ok = 1 "
            "AND c.input_tokens IS NOT NULL AND (? = 0 OR j.tree = ?)",
            (role, scoped, tree),
        ).fetchone()
        if row["n"]:
            return (
                round(int(row["r"]) / row["n"] * calls),
                round(int(row["w"]) / row["n"] * calls),
            )
    return 0, 0


def _billing(so_far: str, provider: str) -> str:
    kind = "subscription" if provider in SUBSCRIPTION else "metered"
    return kind if so_far in ("", kind) else "mixed"


def _levels(conn: sqlite3.Connection, tree: str) -> list[int]:
    return [
        int(row["level"])
        for row in conn.execute(
            "SELECT DISTINCT level FROM nodes WHERE tree = ? ORDER BY level",
            (tree,),
        )
    ]


def _dump(made: Plan) -> str:
    return json.dumps(asdict(made))


def _load(text: str) -> Plan:
    data = json.loads(text)
    data["older"] = tuple(Older(**one) for one in data["older"])
    return Plan(**data)


def stored(conn: sqlite3.Connection, tree: str) -> Plan | None:
    """The kept answer for ``tree``, or None when there is none for its state.

    None is "not worked out yet", which is not the same as an empty plan
    (nothing to rewrite).
    """
    row = conn.execute(
        "SELECT state, plan FROM tree_upgrade WHERE tree = ?", (tree,)
    ).fetchone()
    if row is None or row["state"] != fingerprint(conn, tree):
        return None
    return _load(row["plan"])


def refresh(database: Database, tree: str) -> Plan:
    """Work the answer out and keep it. Reads on a connection that never takes
    the write lock, so a sync writing beside it is not held up."""
    with database.connect() as conn:
        # the state before, so a change made while this runs leaves an answer
        # that does not match and is worked out again
        state = fingerprint(conn, tree)
        made = plan(conn, tree)
    with database.write() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO tree_upgrade (tree, state, plan, "
            "computed_at) VALUES (?, ?, ?, ?)",
            (
                tree,
                state,
                _dump(made),
                datetime.now(UTC).isoformat(timespec="seconds"),
            ),
        )
    return made


class Keeper(threading.Thread):
    """Works the answer out in the background, one tree at a time.

    A thread of its own, not a job: it is bookkeeping for a page, so it must
    not show as a run, hold a revert off, or count as something running.
    """

    def __init__(self, database: Database) -> None:
        super().__init__(name="upgrade-keeper", daemon=True)
        self._database = database
        self._wanted: dict[str, None] = {}  # in the order it was asked
        self._current: str | None = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stopped = threading.Event()

    def ask(self, tree: str) -> None:
        with self._lock:
            self._wanted.setdefault(tree)
        self._wake.set()

    def working(self, tree: str) -> bool:
        """Whether ``tree``'s answer is asked for and not yet kept."""
        with self._lock:
            return tree in self._wanted or tree == self._current

    def stop(self) -> None:
        """End the thread, waiting for the tree it is on."""
        self._stopped.set()
        self._wake.set()
        if self.is_alive():
            self.join(timeout=_STOP_WAIT)
        with self._lock:
            self._wanted.clear()

    def run(self) -> None:
        while not self._stopped.is_set():
            self._wake.wait()
            self._wake.clear()
            while not self._stopped.is_set():
                with self._lock:
                    self._current = next(iter(self._wanted), None)
                    self._wanted.pop(self._current or "", None)
                if self._current is None:
                    break
                try:
                    refresh(self._database, self._current)
                except Exception:  # noqa: BLE001 - the next ask tries again
                    _logger.exception(
                        "upgrade plan of %s failed", self._current
                    )
                finally:
                    with self._lock:
                        self._current = None


_KEEPERS: weakref.WeakKeyDictionary[Database, Keeper] = (
    weakref.WeakKeyDictionary()
)


def serve(database: Database) -> None:
    """Start the database's keeper. The server does it; a sync run by itself
    (a test, a script) has none, and asks nobody."""
    if database not in _KEEPERS:
        _KEEPERS[database] = Keeper(database)
        _KEEPERS[database].start()


def keeper(database: Database) -> Keeper | None:
    return _KEEPERS.get(database)


def stop(database: Database) -> None:
    """End the keeper before the database closes."""
    if database in _KEEPERS:
        _KEEPERS.pop(database).stop()


def ensure(database: Database, tree: str) -> bool:
    """Make sure the answer for ``tree``'s state is kept or on its way: asks
    the keeper when it is not. True while it is being worked out."""
    with database.connect() as conn:
        if stored(conn, tree) is not None:
            return False
    held = keeper(database)
    if held is None:
        return False
    held.ask(tree)
    return True


def ensure_all(database: Database) -> None:
    """``ensure`` for every tree with topics; the server calls it on start."""
    with database.connect() as conn:
        trees = [
            str(row[0])
            for row in conn.execute("SELECT DISTINCT tree FROM nodes")
        ]
    for tree in trees:
        ensure(database, tree)
