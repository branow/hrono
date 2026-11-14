"""Replay a webERP sync on COPIES of the stored tree and the source mirror.

Usage (from a checkout, so the package under test is the one imported):

    uv run python docs/evaluations/2026-11-weberp/harness/sync_replay.py \
        WORK COMMIT [--snapshot PATH] [--mirror PATH]

WORK is a new directory. The script copies the snapshot database (default
``~/hrono-weberp/db/snap-842d073.db``) and the source mirror (default
``~/hrono-weberp/mirror/webERP.git``, whose AppleDouble ``._*`` files are
dropped) into it, pins the mirror copy's HEAD to COMMIT, points the source at
it and runs ``sync`` in process, with every text model replaced by a
deterministic fake (no network, no spend; the embedding model is the real
one, so topics sit where real vectors put them). Originals are never opened.

It prints, as JSON: what Home would announce before each sync (``announced``:
the sections owed, the calls and the price range, from ``health.upgrade``),
model calls by role, topics that changed parent, the stages and the sync's
outcome counts. Before E072, three files of the
snapshot (sql/demo.sql, sql/mysql/upgrade2.9-2.9a.sql,
companies/weberpdemo/reportwriter/labels.xml) read as changed on every sync,
because each holds a section of encoded data a split leaves out; ``diff``
now compares what a split keeps, so none does. ``--exclude`` adds a glob to
the source's filter.

The mirror's branch (the one its HEAD names) is moved to COMMIT, so a
repeat sync fetches COMMIT again, not the original tip.

``--syncs 3`` repeats the sync on the same copy: after the first, a sync at
the commit the tree is at reports no changed file and makes no model call.

Run it with the snapshot's own commit
(842d073) for "a stored tree synced with no source change", and with 2d8fa77
for the webERP t2 sync.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

from hrono.db.database import Database
from hrono.health import upgrade
from hrono.jobs.model import Job
from hrono.jobs.ops import JobContext
from hrono.llm.client import CompletionRequest, CompletionResult, Usage
from hrono.paths import cache_root
from hrono.tree.sync_chain import sync

TREE = "weberp"


class Fake:
    """Answers by the role of the model asked; counts calls by role."""

    def __init__(self) -> None:
        self.calls: Counter[str] = Counter()

    def complete(self, request: CompletionRequest) -> CompletionResult:
        role = str(request.model.get("role") or request.model.get("name"))
        self.calls[role] += 1
        tail = request.content[-700:]
        if role == "judge":
            return CompletionResult("major", Usage(1, 1))
        if role == "insights":
            return CompletionResult(
                '{"findings": [], "dropped": [], "looked": "nothing"}',
                Usage(1, 1),
            )
        if role == "condense":
            return CompletionResult(tail[-300:], Usage(1, 1))
        digest = hashlib.sha256(request.content.encode()).hexdigest()[:8]
        return CompletionResult(f"{tail} ({digest})", Usage(1, 1))


def parents(db: Database) -> dict[int, int]:
    with db.connect() as conn:
        return {
            int(row["child_id"]): int(row["parent_id"])
            for row in conn.execute(
                "SELECT child_id, parent_id FROM node_children"
            )
        }


def one(db: Database, work: Path, commit: str) -> dict[str, object]:
    """One sync of the copy, every text model a fake."""
    before = parents(db)
    with db.connect() as conn:
        plan = upgrade.plan(conn, TREE)
    fake = Fake()
    job = Job(
        id="replay",
        parent_id=None,
        tree=TREE,
        op="sync-tree",
        scope={},
        status="running",
        error=None,
        created_at="t",
        updated_at="t",
    )
    outcome = sync(
        job, JobContext(db, None, cache_root(work / "hrono.db")), client=fake
    )
    after = parents(db)
    moved = [c for c in before if c in after and before[c] != after[c]]
    return {
        "commit": commit,
        "announced": {
            "sections": plan.owed,
            "older": len(plan.older),
            "calls": [plan.calls_low, plan.calls],
            "usd": [plan.usd_low, plan.usd],
            "billing": plan.billing,
        }
        if plan
        else None,
        "calls": dict(fake.calls),
        "parents_changed": len(moved),
        "moved_children": moved,
        "repaired": outcome["repaired"],
        "adopted": outcome["adopted"],
        "topics_judged": outcome["judged"],
        "changed": outcome["changed"],
        "stages": [
            [s["op"], round(s["seconds"], 1)] for s in outcome["stages"]
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("commit")
    ap.add_argument(
        "--snapshot",
        type=Path,
        default=Path.home() / "hrono-weberp/db/snap-842d073.db",
    )
    ap.add_argument(
        "--mirror",
        type=Path,
        default=Path.home() / "hrono-weberp/mirror/webERP.git",
    )
    ap.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="a glob added to the source's exclude filter (repeatable)",
    )
    ap.add_argument(
        "--syncs",
        type=int,
        default=1,
        help="sync this many times in a row; prints one result per sync",
    )
    args = ap.parse_args()
    work: Path = args.work.resolve()
    work.mkdir(parents=True)
    shutil.copy(args.snapshot, work / "hrono.db")
    mirror = work / "webERP.git"
    shutil.copytree(args.mirror, mirror, ignore=shutil.ignore_patterns("._*"))
    subprocess.run(
        [
            "git",
            "--git-dir",
            str(mirror),
            "update-ref",
            "HEAD",
            args.commit,
        ],
        check=True,
    )
    db = Database.at(work / "hrono.db")
    with db.write() as conn:
        row = conn.execute(
            "SELECT config FROM registry WHERE collection = 'sources'"
        ).fetchone()
        config = json.loads(row["config"])
        config["url"] = str(mirror)
        config["filter"]["exclude"] += args.exclude
        conn.execute(
            "UPDATE registry SET config = ? WHERE collection = 'sources'",
            (json.dumps(config),),
        )
    runs = [one(db, work, args.commit) for _ in range(args.syncs)]
    print(json.dumps(runs[0] if args.syncs == 1 else runs, indent=1))
    db.close()


if __name__ == "__main__":
    sys.exit(main())
