"""The ``trees`` collection: which sources a tree is the map over.

`hrono tree maintain <name>` takes the tree as a required argument, but a build
that loaded every embedded section regardless would make a second named tree a
duplicate of the first over the whole corpus, with every section belonging to
both. A tree needs to say what it is a map OF.

It says it by naming SOURCES, not sections: ``sections.source`` already records
the registered source a chunk came from, so the association is declared once
per corpus instead of restamped on every ingest.

A tree with no entry here keeps the old behavior — every embedded section —
which is what makes this collection additive: an existing database contains
exactly what it contained before anyone declares a tree.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter, field_validator
from pydantic import ValidationError as PydanticError

from hrono.errors import Conflict, DomainError, NotFound
from hrono.profile.store import config_path
from hrono.registry import store
from hrono.registry.descriptor import (
    Descriptor,
    RegistryName,
    Removal,
    ValidationContext,
    ValidationFailed,
)
from hrono.registry.write import content_hash

DEFAULT_TREE = "default"
INSIGHTS_THRESHOLD = 500_000
MAX_INSIGHTS_THRESHOLD = 100_000_000  # characters; a bigger value never fires


class Tree(BaseModel):
    name: RegistryName = Field(
        title="Name",
        description="What the switcher, recall and the command line call it.",
    )
    sources: list[str] = Field(
        min_length=1,
        title="Sources",
        description=(
            "The registered sources it maps. Only these are grouped into it."
        ),
    )
    lookups: bool = Field(
        default=False,
        title="Look into other topics",
        description=(
            "While writing a brief, read the files of the other topics it "
            "sends to or takes from. Briefs say more about how parts fit, at "
            "a few more model calls each."
        ),
    )

    insights: bool = Field(
        default=False,
        title="Insights",
        description=(
            "Have a strong model review the biggest topics and add what it "
            "finds to their briefs. Off by default: each pass is billed, "
            "about $2.50 at API prices (a subscription is not billed "
            "per token)."
        ),
    )
    insights_threshold: int = Field(
        default=INSIGHTS_THRESHOLD,
        gt=0,
        le=MAX_INSIGHTS_THRESHOLD,
        title="Insights threshold",
        examples=[INSIGHTS_THRESHOLD],
        description=(
            "A topic gets a review once the briefs under it that no review "
            "has covered hold this many characters. The root always gets one."
        ),
    )

    @field_validator("insights_threshold", mode="before")
    @classmethod
    def _not_a_flag(cls, value: object) -> object:
        """`true` is 1 to pydantic's lax int; a flag is not a size."""
        if isinstance(value, bool):
            raise ValueError("must be a whole number of characters")
        return value


def _validate(config: dict[str, object], context: ValidationContext) -> None:
    """Reject a tree naming a source that is not registered or already claimed.

    The reference check is the same one every other collection makes: a tree
    whose source does not exist builds an empty map and reports success, which
    is an op that declines work and still says it worked.

    The CLAIM check is new and load-bearing: ``sections`` has no tree column,
    so a source ingested by two trees is one set of rows both trees mutate.
    Tree A's reconcile drops the rows out of tree B's memberships (the FK
    cascade), and B's next diff sees source-level hashes unchanged and reports
    nothing to do — the sections are gone from B with no record and no error.
    One source therefore belongs to at most one tree, enforced here where the
    overlap is declared rather than at ingest where it is already a corruption.
    """
    name = str(config.get("name", ""))
    named = [str(entry) for entry in config.get("sources", ())]
    with context.database.connect() as conn:
        known = {str(row["name"]) for row in store.list_all(conn, "sources")}
        claims = {
            str(row["name"]): json.loads(row["config"]).get("sources", ())
            for row in store.list_all(conn, "trees")
        }
    missing = sorted(set(named) - known)
    if missing:
        raise ValidationFailed(
            "tree names unregistered sources: " + ", ".join(missing)
        )
    taken = sorted(
        f"{source} (tree {other})"
        for other, sources in claims.items()
        if other != name
        for source in set(named) & {str(entry) for entry in sources}
    )
    if taken:
        raise ValidationFailed(
            "a source belongs to at most one tree; already claimed: "
            + ", ".join(taken)
        )


def _before_delete(name: str, context: ValidationContext) -> Removal | None:
    """Count what removing a tree takes with it, or refuse while it works.

    The tree's topics, briefs and history go with its config (`_on_delete`),
    so there is nothing left for an unscoped next build to be warned about.
    """
    with context.database.connect() as conn:
        refuse_while_working(conn, name, "remove")
        return Removal(
            kind="tree",
            name=name,
            topics=_scalar(
                conn, "SELECT COUNT(*) FROM nodes WHERE tree = ?", name
            ),
            briefs=_scalar(
                conn,
                "SELECT COUNT(*) FROM briefs b "
                "JOIN nodes n ON n.id = b.node_id WHERE n.tree = ?",
                name,
            ),
            runs=_scalar(
                conn,
                "SELECT COUNT(*) FROM jobs "
                "WHERE tree = ? AND parent_id IS NULL",
                name,
            ),
        )


def _on_delete(conn: sqlite3.Connection, name: str) -> None:
    """Delete every row the tree owns, in the transaction that drops its config.

    The tables are found from the schema (every one with a `tree` column), so a
    table added later is covered without anyone remembering this list. Topics
    take their briefs, members, pins, notes and reviews with them by cascade.
    """
    conn.execute(
        "DELETE FROM changes WHERE run IN "
        "(SELECT id FROM jobs WHERE tree = ? AND parent_id IS NULL)",
        (name,),
    )
    conn.execute(
        "DELETE FROM reverts WHERE run IN "
        "(SELECT id FROM jobs WHERE tree = ? AND parent_id IS NULL)",
        (name,),
    )
    for table in tree_tables(conn):
        conn.execute(f"DELETE FROM {table} WHERE tree = ?", (name,))  # noqa: S608


def _scalar(conn: sqlite3.Connection, sql: str, *args: object) -> int:
    return int(conn.execute(sql, args).fetchone()[0])


def tree_tables(conn: sqlite3.Connection) -> list[str]:
    """Every table with a `tree` column: where a tree's name is stored."""
    return [
        str(row["name"])
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        if any(
            col["name"] == "tree"
            for col in conn.execute(f"PRAGMA table_info({row['name']})")  # noqa: S608
        )
    ]


def refuse_while_working(
    conn: sqlite3.Connection, tree: str, verb: str
) -> None:
    """A tree with a job waiting or running is not changed under it."""
    busy = _scalar(
        conn,
        "SELECT COUNT(*) FROM jobs WHERE tree = ? "
        "AND status IN ('pending', 'running')",
        tree,
    )
    if busy:
        raise Conflict(
            f"a job is running on tree {tree}; wait for it or cancel it "
            f"before you {verb} the tree",
            details={"reason": "busy", "tree": tree, "verb": verb},
        )


# What a rename leaves alone: files of the user, outside the server (D26).
EXPORT_FOLDERS = "export folders made under the old name"


def agent_file(old: str, home: Path | None = None) -> Path | None:
    """The plugin's settings file of this machine's hrono home, only when one
    of its projects names tree ``old``; hrono does not edit it."""
    path = (home or config_path().parent) / "agent.json"
    try:
        projects = json.loads(path.read_text(encoding="utf-8"))["projects"]
        named = any(p.get("tree") == old for p in projects.values())
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return None
    return path if named else None


def outside(old: str, home: Path | None = None) -> list[str]:
    """What still says ``old`` after a rename, in English (the API's answer)."""
    path = agent_file(old, home)
    return ([f"project entries in {path}"] if path else []) + [EXPORT_FOLDERS]


def rename(conn: sqlite3.Connection, old: str, new: str) -> None:
    """Rename a tree in one transaction: its row, its config and its data.

    No model call: freshness keys on content and prompts, never on the tree's
    name, so nothing goes stale. Refused when `new` is taken (a registered
    tree, or one that already holds data) or a job is working on `old`.
    """
    row = store.get(conn, "trees", old)
    if row is None:
        raise NotFound(f"no trees named {old}")
    try:  # the dashboard's Name field reaches here unchecked
        new = TypeAdapter(RegistryName).validate_python(new)
    except PydanticError as exc:
        long = exc.errors()[0]["type"] == "string_too_long"
        raise ValidationFailed(
            "A tree name is at most 200 characters"
            if long
            else "A tree name has no spaces or slashes",
            details={
                "reason": "name-too-long" if long else "not-a-name",
                "name": new,
            },
        ) from exc
    if new == old:
        raise Conflict(f"tree {old} already has that name")
    if store.get(conn, "trees", new) is not None or any(
        conn.execute(
            f"SELECT 1 FROM {table} WHERE tree = ? LIMIT 1", (new,)
        ).fetchone()  # noqa: S608
        for table in tree_tables(conn)
    ):
        raise Conflict(
            f"name taken: a tree called {new} already exists",
            details={"reason": "name-taken", "name": new},
        )
    refuse_while_working(conn, old, "rename")
    config = json.loads(row["config"])
    config["name"] = new
    body = json.dumps(config)
    conn.execute(
        "UPDATE registry SET name = ?, config = ?, content_hash = ? "
        "WHERE collection = 'trees' AND name = ?",
        (new, body, content_hash(body), old),
    )
    for table in tree_tables(conn):
        conn.execute(f"UPDATE {table} SET tree = ? WHERE tree = ?", (new, old))  # noqa: S608
    # a revert writes back the journaled rows whole (`db/journal.py`), so their
    # stored name follows too, or undoing an earlier run splits the tree
    conn.execute(
        "UPDATE changes SET before = json_set(before, '$.tree', quote(?)) "
        "WHERE json_extract(before, '$.tree') = quote(?)",
        (new, old),
    )


TREES = Descriptor(
    collection="trees",
    model=Tree,
    secret_paths=(),
    write_role="writer",
    validate=_validate,
    before_delete=_before_delete,
    on_delete=_on_delete,
)


def is_known(conn: sqlite3.Connection, tree: str) -> bool:
    """Whether work may be queued for ``tree``: registered, or the default.

    A database nobody has partitioned has exactly one tree, `default`, with no
    registry row; any other name that is not registered is a typo.
    """
    return tree == DEFAULT_TREE or store.get(conn, "trees", tree) is not None


def sources_of(conn: sqlite3.Connection, tree: str) -> tuple[str, ...] | None:
    """The sources a tree is the map over, or None when it declares no entry.

    None is not "no sources" — it is "unscoped", the behavior every database
    built before this collection existed already has. An entry always names at
    least one source, so an empty tuple never reaches a caller.
    """
    row = store.get(conn, "trees", tree)
    if row is None:
        return None
    return tuple(
        str(name) for name in json.loads(row["config"]).get("sources", ())
    )


def looks_up(conn: sqlite3.Connection, tree: str) -> bool:
    """Whether a tree's leaf briefs are written with lookups."""
    row = store.get(conn, "trees", tree)
    return bool(row is not None and json.loads(row["config"]).get("lookups"))


class SharedCorpus(DomainError):
    """An unscoped tree would ingest sources another tree already maps."""

    code = "shared-corpus"


def ingest_sources(conn: sqlite3.Connection, tree: str) -> tuple[str, ...]:
    """The sources an ingesting op (update/maintain) may mutate for ``tree``.

    ``scoped_sources`` with one refusal on top: an UNSCOPED tree maps every
    source, and once any other tree is registered that overlap is a
    corruption — both trees reconciling one set of section rows. A scoped tree
    cannot overlap (``_validate`` refuses the claim), so the only door left is
    the unscoped default, and this closes it at the moment it would do harm
    rather than at registration, which an existing database never re-runs.
    """
    if sources_of(conn, tree) is None:
        others = sorted(
            str(row["name"])
            for row in store.list_all(conn, "trees")
            if str(row["name"]) != tree
        )
        if others:
            raise SharedCorpus(
                f"tree {tree} is unscoped and would ingest sources that "
                f"belong to {', '.join(others)}; register it with its own "
                f"sources first (hrono tree config set {tree})"
            )
    return scoped_sources(conn, tree)


def scoped_sources(conn: sqlite3.Connection, tree: str) -> tuple[str, ...]:
    """The registered sources this tree ingests, in registry order.

    Every source when the tree declares no entry, which is the behavior
    `maintain` and `update` had for every tree at once: both iterated the whole
    registry, so `hrono tree sync beta` pulled alpha's sources into beta by the
    incremental door even after the build learned to scope itself.

    Intersected with what is actually registered, so a tree naming a source
    that has since been deleted simply does not ingest it.
    """
    scope = sources_of(conn, tree)
    names = tuple(str(row["name"]) for row in store.list_all(conn, "sources"))
    if scope is None:
        return names
    return tuple(name for name in names if name in scope)
