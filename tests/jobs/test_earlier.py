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
    assert "since the restart" in (outcome.read(whole).since or "")
    db.close()


def test_a_fresh_job_carries_nothing(tmp_path: Path) -> None:
    db = Database.at(tmp_path / "hrono.db")
    with db.write() as conn:
        store.insert(conn, "job_b", None, "t", "sync-tree", "{}", NOW)
    assert earlier.carried(db, "job_b") is None
    db.close()


def _wrote_briefs(
    db: Database, nodes: list[int], times: list[str], op: str = "insert"
) -> None:
    """Journal rows of briefs written for ``nodes`` (one row per entry of
    ``times``: a gate that sends a brief back and has it written again).
    ``op`` 'update' is a brief the judge kept: its judged signature moved."""
    with db.write() as conn:
        for node in nodes:
            conn.execute(
                "INSERT OR IGNORE INTO nodes(id, tree, level, label, "
                "created_at) VALUES (?, 't', 1, ?, ?)",
                (node, node, NOW),
            )
            for at in times:
                conn.execute(
                    "INSERT INTO changes (run, tbl, op, row, created_at) "
                    "VALUES ('job_a', 'briefs', ?, ?, ?)",
                    (op, node, at),
                )


def test_a_brief_the_gate_retried_counts_once_not_per_call(
    tmp_path: Path,
) -> None:
    db = Database.at(tmp_path / "hrono.db")
    _job_with(db, {"stages": [], "current": {"op": "brief-upper"}})
    # 3 topics briefed before the restart, each written twice (a retry), and
    # 7 ledger rows: 3 briefs written, not 7
    _wrote_briefs(
        db, [1, 2, 3], ["2026-11-14T09:00:00.100Z", "2026-11-14T09:01:00.100Z"]
    )
    with db.write() as conn:
        for _ in range(7):
            conn.execute(
                "INSERT INTO llm_calls (job_id, model, role, provider, "
                "duration_ms, ok, created_at) VALUES "
                "('job_a', 'm', 'brief-upper', 'p', 1, 1, ?)",
                ("2026-11-14T09:00:00+00:00",),
            )
    result = {
        "stages": [
            {"op": "brief-upper", "seconds": 1, "result": {"briefed": 0}}
        ],
        "earlier": {"at": NOW, "stages": [], "cut": "brief-upper"},
    }
    with db.connect() as conn:
        whole = earlier.whole_job(conn, "job_a", result)
    assert whole["stages"][0]["result"]["briefed"] == 3
    db.close()


def test_a_topic_briefed_before_and_after_the_restart_counts_once(
    tmp_path: Path,
) -> None:
    db = Database.at(tmp_path / "hrono.db")
    _job_with(db, {"stages": [], "current": {"op": "brief-upper"}})
    _wrote_briefs(db, [1, 2], ["2026-11-14T09:00:00.100Z"])
    _wrote_briefs(db, [2], ["2026-11-14T10:00:05.000Z"])
    result = {
        "stages": [
            {
                "op": "brief-upper",
                "seconds": 1,
                "started": "2026-11-14T10:00:01+00:00",
                "ended": "2026-11-14T10:00:09+00:00",
                "result": {"briefed": 1},
            }
        ],
        "earlier": {"at": NOW, "stages": [], "cut": "brief-upper"},
    }
    with db.connect() as conn:
        whole = earlier.whole_job(conn, "job_a", result)
    assert whole["stages"][0]["result"]["briefed"] == 2  # topics 1 and 2
    db.close()


def test_sections_measured_are_not_added_across_runs(tmp_path: Path) -> None:
    db = Database.at(tmp_path / "hrono.db")
    _job_with(db, {"stages": []})
    result = {
        "stages": [{"op": "monitor", "seconds": 1, "result": {"measured": 21}}],
        "measured": 21,
        "earlier": {
            "at": NOW,
            "stages": [
                {"op": "monitor", "seconds": 1, "result": {"measured": 19}}
            ],
            "cut": None,
        },
    }
    with db.connect() as conn:
        whole = earlier.whole_job(conn, "job_a", result)
    assert whole["measured"] == 21
    assert whole["stages"][0]["result"]["measured"] == 21
    db.close()


def test_a_stage_that_finished_before_the_restart_keeps_its_own_count(
    tmp_path: Path,
) -> None:
    # cut after brief-upper finished (in embed): brief-upper wrote topics
    # 1-3, and adopt, after the restart, wrote topics 2 and 3 again; the
    # brief-upper line still says the 3 it wrote, adopt its 2
    db = Database.at(tmp_path / "hrono.db")
    _job_with(db, {"stages": [], "current": {"op": "embed"}})
    _wrote_briefs(db, [1, 2, 3], ["2026-11-14T09:00:00.100Z"])
    _wrote_briefs(db, [2, 3], ["2026-11-14T10:00:05.000Z"])
    result = {
        "stages": [
            {"op": "brief-upper", "seconds": 1, "result": {"briefed": 0}},
            {"op": "adopt", "seconds": 1, "result": {"briefed": 2}},
        ],
        "earlier": {
            "at": NOW,
            "stages": [
                {"op": "brief-upper", "seconds": 1, "result": {"briefed": 3}}
            ],
            "cut": "embed",
        },
    }
    with db.connect() as conn:
        whole = earlier.whole_job(conn, "job_a", result)
    said = [outcome.read(s["result"]).did for s in whole["stages"]]
    assert said == [["3 briefs written"], ["2 briefs written"]]
    db.close()


def test_a_topic_adopt_rewrote_after_the_restart_stays_counted_in_the_cut_stage(
    tmp_path: Path,
) -> None:
    # cut inside brief-upper: topics 1 and 2 written before the restart; run
    # 2's brief-upper wrote topic 3 (its own count 1); adopt then rewrote
    # topics 2 and 3. brief-upper wrote 3 topics, adopt 2
    db = Database.at(tmp_path / "hrono.db")
    _job_with(db, {"stages": [], "current": {"op": "brief-upper"}})
    _wrote_briefs(db, [1, 2], ["2026-11-14T09:00:00.100Z"])
    _wrote_briefs(db, [3], ["2026-11-14T10:00:05.000Z"])
    _wrote_briefs(db, [2, 3], ["2026-11-14T10:00:20.000Z"])
    result = {
        "stages": [
            {
                "op": "brief-upper",
                "seconds": 1,
                "started": "2026-11-14T10:00:01+00:00",
                "ended": "2026-11-14T10:00:09+00:00",
                "result": {"briefed": 1},
            },
            {
                "op": "adopt",
                "seconds": 1,
                "started": "2026-11-14T10:00:10+00:00",
                "ended": "2026-11-14T10:00:30+00:00",
                "result": {"briefed": 2},
            },
        ],
        "earlier": {"at": NOW, "stages": [], "cut": "brief-upper"},
    }
    with db.connect() as conn:
        whole = earlier.whole_job(conn, "job_a", result)
    said = [outcome.read(s["result"]).did for s in whole["stages"]]
    assert said == [["3 briefs written"], ["2 briefs written"]]
    db.close()


def test_a_topic_the_judge_kept_is_not_counted_as_a_brief_written(
    tmp_path: Path,
) -> None:
    # cut inside brief-upper: topics 1 and 2 were written before the restart;
    # topic 3 was only judged and kept (a journal update, no insert), before
    # the restart and again inside this run's own stage
    db = Database.at(tmp_path / "hrono.db")
    _job_with(db, {"stages": [], "current": {"op": "brief-upper"}})
    _wrote_briefs(db, [1, 2], ["2026-11-14T09:00:00.100Z"])
    _wrote_briefs(db, [3], ["2026-11-14T09:00:30.000Z"], op="update")
    _wrote_briefs(db, [1], ["2026-11-14T10:00:05.000Z"], op="update")
    result = {
        "stages": [
            {
                "op": "brief-upper",
                "seconds": 1,
                "started": "2026-11-14T10:00:01+00:00",
                "ended": "2026-11-14T10:00:09+00:00",
                "result": {"briefed": 0},
            }
        ],
        "earlier": {"at": NOW, "stages": [], "cut": "brief-upper"},
    }
    with db.connect() as conn:
        whole = earlier.whole_job(conn, "job_a", result)
    said = [outcome.read(s["result"]).did for s in whole["stages"]]
    # topics 1 and 2: topic 1's update in this run's window is no rewrite of it
    assert said == [["2 briefs written"]]
    db.close()


def test_the_journal_tells_a_brief_written_from_one_the_judge_kept(
    tmp_path: Path,
) -> None:
    # what the count above relies on, read off the real journal: a rewrite is
    # an insert (REPLACE), a kept brief an update
    from hrono.db import journal
    from hrono.summarize import briefs

    db = Database.at(tmp_path / "hrono.db")
    with db.write() as conn:
        nodes = [
            int(
                conn.execute(
                    "INSERT INTO nodes(tree, level, label, created_at) "
                    "VALUES ('t', 1, -1, 'x')"
                ).lastrowid
            )
            for _ in range(2)
        ]
        for node in nodes:
            briefs.upsert(
                conn,
                node,
                "a brief",
                model_name="m",
                prompt_name="p",
                prompt_hash="h",
                member_signature="s",
                input_tokens=1,
                output_tokens=1,
            )
    with journal.recording("job_a"), db.write() as conn:
        briefs.upsert(
            conn,
            nodes[0],
            "a brief written again",
            model_name="m",
            prompt_name="p",
            prompt_hash="h",
            member_signature="s",
            input_tokens=1,
            output_tokens=1,
        )
        briefs.mark_judged(conn, nodes[1], "s")
    with db.connect() as conn:
        ops = {
            int(r["row"]): r["op"]
            for r in conn.execute(
                "SELECT row, op FROM changes WHERE tbl = 'briefs'"
            )
        }
    assert ops == {nodes[0]: "insert", nodes[1]: "update"}
    db.close()
