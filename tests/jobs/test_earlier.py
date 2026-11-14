"""A job run again after a restart: what the runs before it did is kept."""

import json
from pathlib import Path

from hrono.db.database import Database
from hrono.jobs import earlier, store
from hrono.jobs.stages import Stages
from hrono.server import outcome

NOW = "2026-11-14T10:00:00+00:00"


def _job_with(db: Database, result: dict[str, object]) -> str:
    with db.write() as conn:
        store.insert(conn, "job_a", None, "t", "sync-tree", "{}", NOW)
        store.set_status(
            conn, "job_a", "running", None, NOW, json.dumps(result)
        )
    return "job_a"


def test_a_run_cut_twice_keeps_every_finished_stage(tmp_path: Path) -> None:
    db = Database.at(tmp_path / "hrono.db")
    first = {
        "stages": [{"op": "propagate", "seconds": 1, "result": {"judged": 5}}],
        "current": {"op": "brief"},
    }
    _job_with(db, first)
    second = Stages.for_job(db, "job_a")
    # the second run is cut in turn; its progress (stored as it ran) is
    # what the third reads
    second.run("propagate", lambda: {"judged": 2})
    third = earlier.carried(db, "job_a")
    assert [s["result"]["judged"] for s in third["stages"]] == [5, 2]
    db.close()


def test_a_cut_judge_stage_cannot_be_added_up_and_says_so(
    tmp_path: Path,
) -> None:
    db = Database.at(tmp_path / "hrono.db")
    result = {
        "judged": 1,
        "stages": [{"op": "propagate", "seconds": 1, "result": {"judged": 1}}],
        "earlier": {"at": NOW, "stages": [], "cut": "propagate"},
    }
    with db.connect() as conn:
        whole = earlier.whole_job(conn, "none", result)
    assert whole["since_restart"] == NOW
    assert any("since the restart" in line for line in outcome.read(whole).did)
    db.close()


def test_a_fresh_job_carries_nothing(tmp_path: Path) -> None:
    db = Database.at(tmp_path / "hrono.db")
    with db.write() as conn:
        store.insert(conn, "job_b", None, "t", "sync-tree", "{}", NOW)
    assert earlier.carried(db, "job_b") is None
    db.close()


def test_upper_briefs_a_cut_run_wrote_count_from_the_ledger(
    tmp_path: Path,
) -> None:
    db = Database.at(tmp_path / "hrono.db")
    _job_with(db, {"stages": [], "current": {"op": "brief-upper"}})
    with db.write() as conn:
        for _ in range(3):
            conn.execute(
                "INSERT INTO llm_calls (job_id, model, role, provider, "
                "duration_ms, ok, created_at) VALUES "
                "('job_a', 'm', 'brief-upper', 'p', 1, 1, ?)",
                ("2026-11-14T09:00:00+00:00",),
            )
    result = {
        "stages": [
            {"op": "brief-upper", "seconds": 1, "result": {"briefed": 1}}
        ],
        "earlier": {"at": NOW, "stages": [], "cut": "brief-upper"},
    }
    with db.connect() as conn:
        whole = earlier.whole_job(conn, "job_a", result)
    assert whole["stages"][0]["result"]["briefed"] == 4
    db.close()
