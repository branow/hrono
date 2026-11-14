"""A brief call that times out leaves its topic for the next run (O5).

The real claude-code client over a stub ``claude`` that never answers for one
topic: the job finishes the other, says how many topics it left, stores
nothing for the stuck one and leaves it stale, and the next run with a claude
that answers writes it.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from hrono.db.database import Database
from hrono.jobs.ops import JobContext
from hrono.llm.claude_code import ClaudeCodeClient
from hrono.summarize import briefs
from hrono.summarize.brief import brief
from tests.claude_stub import pids, stub_claude
from tests.claude_stub import result as frame
from tests.summarize.test_brief import job
from tests.summarize.test_brief_scope import NEW, db  # noqa: F401


def test_a_real_claude_stuck_on_one_topic_leaves_that_topic_only(
    db: tuple[Database, int, int],  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database, one, two = db
    bin_dir = tmp_path / "bin"
    stub_claude(bin_dir, answer=frame(NEW), hang_on="b.py")  # topic two
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")

    outcome = brief(
        job(),
        JobContext(database),
        client=ClaudeCodeClient(tmp_path / "cli", timeout=1),
    )

    assert outcome["topics_left"] == 1 and outcome["briefed"] == 1
    with database.connect() as conn:
        rows = [briefs.get(conn, node) for node in (one, two)]
    assert rows[0] is not None and rows[0]["stale"] == 0
    assert rows[1] is not None and rows[1]["stale"] == 1
    for pid in pids(bin_dir):
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)

    stub_claude(bin_dir, answer=frame(NEW))
    outcome = brief(
        job(),
        JobContext(database),
        client=ClaudeCodeClient(tmp_path / "cli"),
    )

    assert outcome["briefed"] == 1 and "topics_left" not in outcome
