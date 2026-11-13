"""The shared ``update_log`` audit trail: one row per lifecycle decision.

Written by both the propagate cascade and the incubator, so the single writer
lives here rather than being re-implemented per domain: the dashboard reads one
table with one shape whatever produced the row. ``verdict`` says what was
decided, ``action`` what was done with it, and ``climbed_to`` is the cascade's
stop node (null for anything that does not climb).
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime


def record(
    conn: sqlite3.Connection,
    tree: str,
    node_id: int,
    verdict: str,
    action: str,
    climbed_to: int | None = None,
    gate: str = "",
) -> None:
    """Append one audit row for a node-level update decision.

    ``gate`` says what decided a verdict: ``ast-equal`` (the non-model check
    of ``summarize/mechanical.py``) or ``judge``; empty for rows that no
    verdict gate wrote.
    """
    conn.execute(
        "INSERT INTO update_log(tree, node_id, verdict, action, climbed_to, "
        "gate, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            tree,
            node_id,
            verdict,
            action,
            climbed_to,
            gate,
            datetime.now(UTC).isoformat(),
        ),
    )


# A log view that renders forty thousand rows is one nobody opens twice.
PAGE = 100

RETENTION_DAYS = 90  # lifecycle decisions older than this are swept


def prune(conn: sqlite3.Connection, cutoff: str) -> int:
    """Delete decisions older than ``cutoff``; return how many went.

    Nothing ever deleted a row here, so the audit trail grew for the life of
    the database. Ninety days outlives any debugging of a decision while
    keeping the table a log instead of an archive.
    """
    return int(
        conn.execute(
            "DELETE FROM update_log WHERE created_at < ?", (cutoff,)
        ).rowcount
    )


def _match(
    tree: str, verdict: str, action: str, node_id: int
) -> tuple[str, list[object]]:
    where = "tree = ?"
    args: list[object] = [tree]
    for column, value in (
        ("verdict", verdict),
        ("action", action),
        ("node_id", node_id),
    ):
        if value:
            where += f" AND {column} = ?"
            args.append(value)
    return where, args


def count(
    conn: sqlite3.Connection,
    tree: str,
    verdict: str = "",
    action: str = "",
    node_id: int = 0,
) -> int:
    """How many decisions match.

    The count matters as much as the rows: "showing 100 of 100" and "showing
    100 of 41,000" are different situations, and a page that shows only the
    first cannot tell them apart.
    """
    where, args = _match(tree, verdict, action, node_id)
    return int(
        conn.execute(
            f"SELECT COUNT(*) FROM update_log WHERE {where}", args
        ).fetchone()[0]
    )


def recent(
    conn: sqlite3.Connection,
    tree: str,
    limit: int = PAGE,
    offset: int = 0,
    verdict: str = "",
    action: str = "",
    node_id: int = 0,
) -> tuple[sqlite3.Row, ...]:
    """One page of a tree's decisions, newest first.

    Filter and page are SQL, so a log of forty thousand rows costs one page
    to read, not the log.
    """
    where, args = _match(tree, verdict, action, node_id)
    return tuple(
        conn.execute(
            "SELECT id, node_id, verdict, action, climbed_to, gate, created_at "
            f"FROM update_log WHERE {where} ORDER BY id DESC "
            "LIMIT ? OFFSET ?",
            (*args, limit, offset),
        ).fetchall()
    )


def kinds(
    conn: sqlite3.Connection, tree: str
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The verdicts and actions a tree's log holds, for the filter's choices."""
    found = [
        tuple(
            str(row[0])
            for row in conn.execute(
                f"SELECT DISTINCT {column} FROM update_log WHERE tree = ? "
                f"ORDER BY {column}",
                (tree,),
            )
        )
        for column in ("verdict", "action")
    ]
    return found[0], found[1]
