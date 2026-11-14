"""What a run changed in the tree, measured before and after it.

A finished run should say what it did to the map — topics added and removed,
sections re-filed, briefs rewritten — and the ops' own counts answer a
different question (what each stage processed). So a composite op takes a
snapshot before its first stage and compares after its last: the difference
is the one thing every stage's counts together cannot tell you.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class Snapshot:
    topics: frozenset[int]
    filed: dict[int, int]  # section id -> the topic holding it
    briefs: dict[int, str]  # topic id -> when its brief was written


def snapshot(conn: sqlite3.Connection, tree: str) -> Snapshot:
    """The tree's topics, where each section is filed, and its briefs."""
    topics = frozenset(
        int(row[0])
        for row in conn.execute("SELECT id FROM nodes WHERE tree = ?", (tree,))
    )
    filed = {
        int(row[0]): int(row[1])
        for row in conn.execute(
            "SELECT m.section_id, m.node_id FROM node_members m "
            "JOIN nodes n ON n.id = m.node_id WHERE n.tree = ?",
            (tree,),
        )
    }
    written = {
        int(row[0]): str(row[1])
        for row in conn.execute(
            "SELECT b.node_id, b.created_at FROM briefs b "
            "JOIN nodes n ON n.id = b.node_id WHERE n.tree = ?",
            (tree,),
        )
    }
    return Snapshot(topics, filed, written)


def rewritten(
    conn: sqlite3.Connection, tree: str, before: Snapshot
) -> frozenset[int]:
    """The topics whose brief was written since ``before``, new ones too."""
    return frozenset(
        node
        for node, when in snapshot(conn, tree).briefs.items()
        if before.briefs.get(node) != when
    )


def since(
    conn: sqlite3.Connection, tree: str, before: Snapshot
) -> dict[str, int]:
    """What moved between ``before`` and now, as counts."""
    after = snapshot(conn, tree)
    return {
        "topics_added": len(after.topics - before.topics),
        "topics_removed": len(before.topics - after.topics),
        "sections_refiled": sum(
            1
            for section, node in after.filed.items()
            if section in before.filed and before.filed[section] != node
        ),
        "briefs_rewritten": sum(
            1
            for node, when in after.briefs.items()
            if before.briefs.get(node) != when
        ),
    }


def during(conn: sqlite3.Connection, tree: str, run: str) -> dict[str, int]:
    """What ``run`` moved in ``tree``, as ``since`` counts it, from the journal.

    A job run again after a restart takes its snapshot at the second start; the
    journal holds the writes of every run of the job, and the first entry of a
    row says how it stood when the job began.
    """
    first: dict[str, dict[object, tuple[str, dict[str, object]]]] = {
        "nodes": {},
        "node_members": {},
        "briefs": {},
    }
    born: set[object] = set()  # member rows the run made itself
    for entry in conn.execute(
        "SELECT tbl, op, row, before FROM changes WHERE run = ? "
        "AND tbl IN ('nodes', 'node_members', 'briefs') ORDER BY id",
        (run,),
    ):
        table, op, old = entry["tbl"], entry["op"], old_row(entry["before"])
        key: object = entry["row"]
        if table == "node_members":
            if op == "insert":
                born.add(key)
                continue
            if key in born:
                continue
            key = old["section_id"]
        first[table].setdefault(key, (str(op), old))
    alive = {
        int(row[0])
        for row in conn.execute("SELECT id FROM nodes WHERE tree = ?", (tree,))
    }
    nodes = first.get("nodes", {})
    added = sum(
        1 for k, (op, _) in nodes.items() if op == "insert" and k in alive
    )
    removed = sum(
        1
        for k, (op, old) in nodes.items()
        if op != "insert" and old.get("tree") == tree and k not in alive
    )
    refiled = 0
    for section, (op, old) in first.get("node_members", {}).items():
        if section is None or op != "delete":
            continue
        now = conn.execute(
            "SELECT m.node_id FROM node_members m JOIN nodes n "
            "ON n.id = m.node_id WHERE m.section_id = ? AND n.tree = ?",
            (section, tree),
        ).fetchone()
        refiled += int(now is not None and now[0] != old["node_id"])
    written = 0
    for node, (op, old) in first.get("briefs", {}).items():
        now = conn.execute(
            "SELECT created_at FROM briefs WHERE node_id = ?", (node,)
        ).fetchone()
        if now is not None and node in alive:
            written += int(op == "insert" or old.get("created_at") != now[0])
    return {
        "topics_added": added,
        "topics_removed": removed,
        "sections_refiled": refiled,
        "briefs_rewritten": written,
    }


def old_row(before: object) -> dict[str, object]:
    """A journaled row's old values, ``quote()`` literals undone."""
    if not before:
        return {}
    return {
        column: _plain(literal)
        for column, literal in json.loads(str(before)).items()
    }


def _plain(literal: str) -> object:
    if literal == "NULL":
        return None
    if literal.startswith("'"):
        return literal[1:-1].replace("''", "'")
    try:
        return int(literal)
    except ValueError:
        try:
            return float(literal)
        except ValueError:
            return literal
