"""Data steps that belong to a schema migration, in Python rather than SQL.

A forward-only migration sometimes has to move DATA, not just shape:
`0024_brief_members` takes the member list out of `briefs.text` and stores it
beside the brief, and the rows already written have to move with it or the
change applies only to briefs that do not exist yet. Some of that surgery is not
expressible in SQL — re-splitting a brief into node:// passages is the packer's
job — so a version may register a Python step here and the runner applies it in
the same transaction as that version's ``.sql``.

Steps must be pure functions of the connection, idempotent, and safe on an
empty database: they run once per database, guarded by the same bookkeeping
that guards the SQL.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Callable

_SENTINELS = ("\n\nReferences:\n", "\n\nChildren:\n")


def brief_members(conn: sqlite3.Connection) -> None:
    """Move each brief's member footer into ``briefs.members`` and re-split it.

    The footers are machine-written (``brief``/``brief_upper`` appended them
    from a fixed format), so this is a ``partition`` on a constant sentinel and
    a strip of "- " per line, not prose parsing: a line that does not match the
    format aborts the move for that brief and leaves it untouched. Re-splitting
    through ``store_brief`` rebuilds the node:// section AND its passages, so
    the index stops carrying reference lists as if they were prose.
    """
    from hrono.ingest.store import clear_source
    from hrono.recall import fts
    from hrono.recall.brief_passages import store_brief

    for source in _orphaned_sources(conn):
        clear_source(conn, source)
        fts.clear_source(conn, source)

    rows = conn.execute(
        "SELECT node_id, text, member_signature FROM briefs ORDER BY node_id"
    ).fetchall()
    for row in rows:
        moved = _partition(row["text"])
        if moved is None:
            continue
        prose, members = moved
        conn.execute(
            "UPDATE briefs SET text = ?, members = ? WHERE node_id = ?",
            (prose, json.dumps(members), int(row["node_id"])),
        )
        store_brief(conn, int(row["node_id"]), prose, row["member_signature"])


def upper_signature_over_files(conn: sqlite3.Connection) -> None:
    """Re-sign each upper brief the old formula still called fresh.

    Until this version an upper brief signed the model text of its relations
    (``briefs.outside``); it now signs their files and content hashes. A brief
    whose stored signature equals the OLD value for its node is fresh and gets
    the NEW value, so the upgrade alone rewrites nothing. One that the old
    formula already called stale is left: its members really did change.
    """
    from hrono.summarize import briefs

    for row in conn.execute(
        "SELECT b.node_id AS node_id, b.member_signature AS signed "
        "FROM briefs b WHERE NOT EXISTS ("
        "  SELECT 1 FROM node_members m WHERE m.node_id = b.node_id) "
        "AND EXISTS (SELECT 1 FROM node_children c "
        "            WHERE c.parent_id = b.node_id)"
    ).fetchall():
        node = int(row["node_id"])
        if row["signed"] == _upper_signature_before(conn, node):
            conn.execute(
                "UPDATE briefs SET member_signature = ? WHERE node_id = ?",
                (briefs.member_signature(conn, node), node),
            )


def brief_uses_hashes(conn: sqlite3.Connection) -> None:
    """Record the content hashes a stored used file held when it was read.

    Only a row whose file still matches its signature knows them: the file is
    as the brief read it. One that already moved reads as "earlier text not
    kept", which the judge is told.
    """
    from hrono.summarize import lookup

    for row in conn.execute(
        "SELECT node_id, file, signature FROM brief_uses"
    ).fetchall():
        if lookup.signature(conn, row["file"]) == row["signature"]:
            conn.execute(
                "UPDATE brief_uses SET hashes = ? "
                "WHERE node_id = ? AND file = ?",
                (
                    ",".join(lookup.hashes(conn, row["file"])),
                    row["node_id"],
                    row["file"],
                ),
            )


def brief_files(conn: sqlite3.Connection) -> None:
    """Record the files of each leaf brief that still matches its members.

    A brief whose member signature equals the present one was written from
    exactly these sections; one that already moved has no known earlier
    files, and the judge reads its changes as before.
    """
    from hrono.summarize import briefs

    for row in conn.execute(
        "SELECT b.node_id AS node_id, b.member_signature AS signed "
        "FROM briefs b WHERE EXISTS ("
        "  SELECT 1 FROM node_members m WHERE m.node_id = b.node_id)"
    ).fetchall():
        node = int(row["node_id"])
        if row["signed"] == briefs.member_signature(conn, node):
            conn.execute(
                "UPDATE briefs SET files = ? WHERE node_id = ?",
                (briefs.member_files(conn, node), node),
            )


def _upper_signature_before(conn: sqlite3.Connection, node_id: int) -> str:
    """An upper node's signature as 0053 and earlier computed it.

    Frozen: it must not call the live ``briefs`` text builders. Their wording
    changes with the product, and a stored signature was made from the words of
    its day, so re-reading it through today's words calls every upper stale.
    """
    tokens = [
        f"n{row['child_id']}"
        for row in conn.execute(
            "SELECT child_id FROM node_children WHERE parent_id = ? "
            "ORDER BY child_id",
            (node_id,),
        )
    ]
    if beyond := _outside_0053(conn, node_id):
        tokens.append("o" + hashlib.sha256(beyond.encode()).hexdigest())
    return hashlib.sha256(",".join(tokens).encode("utf-8")).hexdigest()


def _outside_0053(conn: sqlite3.Connection, node_id: int) -> str:
    """The text ``briefs.outside`` returned before migration 54."""
    tree = conn.execute(
        "SELECT tree FROM nodes WHERE id = ?", (node_id,)
    ).fetchone()
    if tree is None:
        return ""
    inside = set(_leaves_under_0053(conn, node_id))
    owner: dict[str, int] = {}
    for row in conn.execute(
        "SELECT m.node_id AS node, s.source AS source, s.path AS path "
        "FROM node_members m JOIN sections s ON s.id = m.section_id "
        "JOIN nodes n ON n.id = m.node_id WHERE n.tree = ? AND n.level = 0 "
        "ORDER BY m.node_id",
        (tree["tree"],),
    ):
        owner.setdefault(f"{row['source']}/{row['path']}", int(row["node"]))
    lines: dict[int, list[str]] = {}
    for row in conn.execute(
        "SELECT node_id, file, statement FROM brief_uses ORDER BY node_id, file"
    ):
        user, other = int(row["node_id"]), owner.get(str(row["file"]))
        if other is None or (user in inside) == (other in inside):
            continue
        here, there = (user, other) if user in inside else (other, user)
        took = (
            f"{_title_0053(conn, here)} took from it"
            if user == here
            else f"it took from {_title_0053(conn, here)}"
        )
        lines.setdefault(there, []).append(
            f"  - {took} (`{row['file']}`): {row['statement']}"
        )
    blocks = []
    for there, taken in lines.items():
        found = conn.execute(
            "SELECT text FROM briefs WHERE node_id = ?", (there,)
        ).fetchone()
        text = found["text"] if found is not None else ""
        hazards = _hazards_0053(text)
        blocks.append(
            "\n".join(
                [
                    f"- {_title_0053(conn, there)}: {_lede_0053(text)}".rstrip(
                        ": "
                    ),
                    *taken,
                    *([f"  Its hazards: {hazards}"] if hazards else []),
                ]
            )
        )
    return "\n".join(blocks)


def _leaves_under_0053(conn: sqlite3.Connection, node_id: int) -> list[int]:
    found, frontier = [], [node_id]
    while frontier:
        node = frontier.pop()
        children = [
            int(row["child_id"])
            for row in conn.execute(
                "SELECT child_id FROM node_children WHERE parent_id = ? "
                "ORDER BY child_id",
                (node,),
            )
        ]
        if children:
            frontier.extend(children)
        else:
            found.append(node)
    return found


def _title_0053(conn: sqlite3.Connection, node_id: int) -> str:
    row = conn.execute(
        "SELECT n.title AS title, b.text AS text FROM nodes n "
        "LEFT JOIN briefs b ON b.node_id = n.id WHERE n.id = ?",
        (node_id,),
    ).fetchone()
    if row is None:
        return "untitled"
    return row["title"] or _first_line_0053(row["text"] or "")


def _hazards_0053(text: str) -> str:
    _, found, rest = text.partition("## Hazards")
    if not found:
        return ""
    return " ".join(rest.split("\n## ", 1)[0].split())[:1200]


def _lede_0053(text: str) -> str:
    for block in text.split("\n\n"):
        stripped = block.strip()
        if stripped and not stripped.startswith("#"):
            return " ".join(stripped.split())[:400]
    return ""


def _first_line_0053(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip().strip("#*").strip()
        if stripped:
            return stripped[:120]
    return "untitled"


def _orphaned_sources(conn: sqlite3.Connection) -> tuple[str, ...]:
    """node:// sources whose node no longer exists.

    A retired node's brief cascades with it, but its node:// passages are keyed
    by SOURCE and nothing cascades those — so the index keeps serving summaries
    of topics the map no longer holds, footers and all. Measured on a
    ~120-section test corpus: 51 of 85 node:// passages belonged to three
    retired nodes. Clearing them is part of taking the reference lists out of
    the index; stopping them being created is the retirement trigger's job
    (``0025_node_brief_cleanup``).
    """
    return tuple(
        row["source"]
        for row in conn.execute(
            "SELECT DISTINCT s.source AS source FROM sections s "
            "WHERE s.source_type = 'node' AND NOT EXISTS ("
            "  SELECT 1 FROM nodes n "
            "  WHERE 'node-' || n.id = s.source)"
        ).fetchall()
    )


def _partition(text: str) -> tuple[str, list[str]] | None:
    """Split a brief into (prose, members), or None when it has no footer."""
    for sentinel in _SENTINELS:
        head, found, tail = text.partition(sentinel)
        if not found:
            continue
        lines = [line for line in tail.splitlines() if line.strip()]
        if not all(line.startswith("- ") for line in lines):
            return None  # not the machine format: leave the brief alone
        return head.rstrip(), [line[2:].strip() for line in lines]
    return None


Step = Callable[[sqlite3.Connection], None]

STEPS: dict[int, Step] = {
    24: brief_members,
    54: upper_signature_over_files,
    55: brief_uses_hashes,
    57: brief_files,
}
