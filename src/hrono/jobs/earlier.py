"""A job run again after a restart reports the whole job's work.

A server stopped (or killed) mid-sync leaves its job to run again from the
top. The stages the first run finished find nothing to do the second time, and
the stage it was cut in finds only what is left of it, so the job's own counts
said "judged 3, briefed 51" over 162 judge calls and 118 brief calls.

The run keeps what the runs before it did: ``carried`` reads the stages the
previous run had finished (and the one it was in) off the job row, the new run
stores them in its own result under ``earlier``, and ``whole_job`` adds them
to the counts when the run ends. A stage the ledger counts one call per item
for (a condensation) is added from the ledger, which also holds the part of
the stage that was cut. A brief stage that finished keeps its own count; the
one that was cut is counted by the topic, from the change journal: the
ledger counts a call the gate sent back as a brief too. The
tree's diff is read from the same journal, which holds the writes of every run
of the job. What cannot be added up (a cut judge stage: a panel of calls per
topic) is said so: "counts since the restart".
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from datetime import UTC, datetime

from hrono.tree import changes

# ledger role -> (stage op, the count it reports, the key it nests under)
_ONE_CALL_EACH: dict[str, tuple[str, str, str | None]] = {
    "condense": ("update", "condensed", "condense"),
}
# the stage that writes the briefs of the topics at a level (0 is the bottom)
_BRIEF_STAGES = (("brief", "level = 0"), ("brief-upper", "level > 0"))
# a stage cut in the middle whose finished part nothing else records
_UNCOUNTED_WHEN_CUT = frozenset({"propagate", "brief-upper", "repair"})
# a count of the tree, taken between the start and end of ONE run
_NOT_SUMMED = frozenset(
    {
        "tree",
        "tokens",
        "stages",
        "earlier",
        "insights",
        "pinned",
        "skipped_pinned",
        "measured",
    }
)


def carried(database: object, job_id: str) -> dict[str, object] | None:
    """What the runs before this one did, read off the job row; None if none."""
    with database.connect() as conn:  # type: ignore[attr-defined]
        row = conn.execute(
            "SELECT result FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
    previous = _loads(row["result"]) if row is not None else None
    if not previous:
        return None
    before = previous.get("earlier")
    stages = [
        *(before.get("stages", []) if isinstance(before, dict) else []),
        *previous.get("stages", []),
    ]
    current = previous.get("current")
    cut = current.get("op") if isinstance(current, dict) else None
    if not stages and cut is None:
        return None
    return {
        "at": datetime.now(UTC).isoformat(),
        "stages": stages,
        "cut": cut,
    }


def whole_job(
    conn: sqlite3.Connection, job_id: str, result: Mapping[str, object]
) -> dict[str, object]:
    """``result`` with the counts of the runs before it added in."""
    out = dict(result)
    earlier = out.get("earlier")
    if not isinstance(earlier, dict):
        return out
    before = [s for s in earlier.get("stages", []) if isinstance(s, dict)]
    stages = [dict(s) for s in out.get("stages", []) if isinstance(s, dict)]
    ledger = _calls_before(conn, job_id, str(earlier["at"]))
    # the ledger counts a condensation once, finished stage or cut stage
    # alike: it is read instead of the stages' own counts. A finished brief
    # stage keeps its own count; the journal gives the cut one's
    counted = frozenset(key for _, key, _ in _ONE_CALL_EACH.values())
    seen: dict[str, int] = {}
    for old in before:
        op = str(old.get("op"))
        same = [s for s in stages if s.get("op") == op]
        at = seen.get(op, 0)
        seen[op] = at + 1
        if at < len(same):
            same[at]["result"] = _added(
                same[at].get("result"), old.get("result"), counted
            )
            same[at]["seconds"] = round(
                float(same[at].get("seconds") or 0)
                + float(old.get("seconds") or 0),
                2,
            )
    for role, (op, key, nested) in _ONE_CALL_EACH.items():
        if ledger.get(role):
            _add_calls(stages, op, key, nested, ledger[role])
    cut = earlier.get("cut")
    windows = {
        str(s["op"]): (s["started"], s["ended"])
        for s in stages
        if s.get("started") and s.get("ended")
    }
    for op, written in _briefs_before(
        conn, job_id, str(earlier["at"]), windows
    ).items():
        if written and op == cut:
            _add_calls(stages, op, "briefed", None, written)
    for key, value in list(out.items()):
        if key == "tree":
            out[key] = _tree_whole(conn, job_id, value)
        if key in _NOT_SUMMED or isinstance(value, bool):
            continue
        if isinstance(value, int):
            out[key] = value + _earlier_count(before, key)
        elif isinstance(value, Mapping):
            out[key] = {
                inner: n + _earlier_count(before, inner)
                if isinstance(n, int) and not isinstance(n, bool)
                else n
                for inner, n in value.items()
            }
    if stages:
        out["stages"] = stages
    if earlier.get("cut") in _UNCOUNTED_WHEN_CUT:
        out["since_restart"] = earlier["at"]
    return out


def _tree_whole(conn: sqlite3.Connection, job_id: str, now: object) -> object:
    """The tree's diff over the whole job, read from its change journal: the
    run's own diff starts at the restart, after the first run wrote briefs."""
    row = conn.execute(
        "SELECT tree FROM jobs WHERE id = ?", (job_id,)
    ).fetchone()
    if row is None or row["tree"] is None or not isinstance(now, Mapping):
        return now
    return changes.during(conn, str(row["tree"]), job_id)


def _earlier_count(before: list[dict[str, object]], key: str) -> int:
    return sum(_flat_key(old.get("result"), key) for old in before)


def _calls_before(
    conn: sqlite3.Connection, job_id: str, started: str
) -> dict[str, int]:
    rows = conn.execute(
        "SELECT role, COUNT(*) AS n FROM llm_calls "
        "WHERE job_id = ? AND ok = 1 AND created_at < ? GROUP BY role",
        (job_id, started),
    ).fetchall()
    return {str(r["role"]): int(r["n"]) for r in rows}


def _briefs_before(
    conn: sqlite3.Connection,
    job_id: str,
    started: str,
    windows: Mapping[str, tuple[str, str]],
) -> dict[str, int]:
    """The topics whose brief a run before this one wrote and this one's own
    stage did not write again, per stage, counted once however often the gate
    retried. A brief written is an insert in the journal (a replace); a topic
    the judge looked at and kept has an update (its judged signature) and no
    insert, and was not written. A topic another stage (adopt, repair)
    rewrote after the restart was still this stage's before it: only a
    rewrite inside the stage's own window under this run counts as this
    run's."""
    counts: dict[str, int] = {}
    for op, level in _BRIEF_STAGES:
        window = windows.get(op)
        again = (
            " AND c.row NOT IN (SELECT row FROM changes WHERE run = ? "
            "AND tbl = 'briefs' AND op = 'insert' "
            "AND julianday(created_at) >= julianday(?) "
            "AND julianday(created_at) <= julianday(?))"
            if window
            else ""
        )
        args = (job_id, started, *((job_id, *window) if window else ()))
        counts[op] = int(
            conn.execute(
                "SELECT COUNT(DISTINCT c.row) FROM changes c "
                "JOIN nodes n ON n.id = c.row "
                f"WHERE c.run = ? AND c.tbl = 'briefs' AND c.op = 'insert' "
                f"AND n.{level} "
                f"AND julianday(c.created_at) < julianday(?){again}",
                args,
            ).fetchone()[0]
        )
    return counts


def _add_calls(
    stages: list[dict[str, object]],
    op: str,
    key: str,
    nested: str | None,
    count: int,
) -> None:
    for stage in stages:
        if stage.get("op") != op:
            continue
        result = dict(stage.get("result") or {})  # type: ignore[call-overload]
        holder = result
        if nested is not None:
            holder = dict(result.get(nested) or {})  # type: ignore[call-overload]
            result[nested] = holder
        holder[key] = int(holder.get(key, 0)) + count  # type: ignore[call-overload]
        stage["result"] = result
        return


def _added(
    now: object, old: object, skip: frozenset[str]
) -> dict[str, object] | None:
    """Two results of the same stage, counts added (the ``skip`` keys are read
    from the ledger instead)."""
    if not isinstance(old, Mapping):
        return dict(now) if isinstance(now, Mapping) else None
    out = dict(now) if isinstance(now, Mapping) else {}
    for key, value in old.items():
        if isinstance(value, bool) or key in _NOT_SUMMED or key in skip:
            continue
        if isinstance(value, int):
            current = out.get(key, 0)
            if isinstance(current, int) and not isinstance(current, bool):
                out[key] = current + value
        elif isinstance(value, Mapping):
            out[key] = _added(out.get(key), value, skip)
    return out


def _flat_key(value: object, key: str) -> int:
    """The counts named ``key`` in a stage result, at any depth."""
    if not isinstance(value, Mapping):
        return 0
    return sum(
        _flat_key(inner, key)
        if isinstance(inner, Mapping)
        else inner
        if name == key
        and isinstance(inner, int)
        and not isinstance(inner, bool)
        else 0
        for name, inner in value.items()
    )


def _loads(text: object) -> dict[str, object] | None:
    try:
        value = json.loads(str(text)) if text else None
    except ValueError:
        return None
    return value if isinstance(value, dict) else None
