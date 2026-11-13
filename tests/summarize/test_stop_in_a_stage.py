"""A server stop under a composite op's model stage ends the op (O5).

A sync or maintain runs condense, brief and brief-upper as stages, each with a
stage job of its own (``sync-brief``) that is not a row in ``jobs``. The stop
hands back the job the WORKER runs (``JobContext.job_id``) and cancels the
calls in flight: the stage must then start no more calls and raise, so the
composite ends with the server instead of asking the rest of the tree.
A served drive found the brief stage of a sync starting four new ``claude``
calls after Ctrl-C, keeping the process alive past the 25 s wait.
"""

from __future__ import annotations

import pytest

from hrono.db.database import Database
from hrono.jobs import store
from hrono.jobs.ops import JobContext
from hrono.llm.client import (
    Completion,
    CompletionRequest,
    CompletionResult,
    Interrupted,
)
from hrono.summarize import packed
from hrono.summarize.brief import brief
from hrono.summarize.brief_upper import brief_upper
from hrono.summarize.condense import condense
from tests.summarize import test_brief_upper as upper
from tests.summarize import test_condense
from tests.summarize.test_brief import FakeCompletion, job
from tests.summarize.test_brief_scope import db as brief_db  # noqa: F401
from tests.summarize.test_brief_upper import db as upper_db  # noqa: F401
from tests.summarize.test_condense import db as condense_db  # noqa: F401
from tests.summarize.test_packed import Packing
from tests.summarize.test_packed import db as packed_db  # noqa: F401

RUNNING = "job_sync"


class Stopping:
    """The server stops under the first call, as ``Worker.stop`` does it:
    the worker's job goes back to pending, then the call is cut off."""

    def __init__(self, database: Database, inner: Completion) -> None:
        self.calls = 0
        self._database = database
        self._inner = inner

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.calls += 1
        if self.calls == 1:
            with self._database.write() as conn:
                store.release(conn, RUNNING, "t")
            raise Interrupted("claude-code call was cut off by the stop")
        return self._inner.complete(request)


def _running(database: Database) -> JobContext:
    """The context a worker hands a composite op whose job is running."""
    with database.write() as conn:
        store.insert(conn, RUNNING, None, None, "sync-tree", "{}", "t")
        conn.execute(
            "UPDATE jobs SET status = 'running' WHERE id = ?", (RUNNING,)
        )
    return JobContext(database, job_id=RUNNING)


@pytest.fixture(autouse=True)
def _one_call_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HRONO_LLM_CONCURRENCY", "1")


def test_a_stop_under_a_brief_stage_ends_it_with_no_more_calls(
    brief_db: tuple[Database, int, int],  # noqa: F811
) -> None:
    database, _, _ = brief_db
    client = Stopping(database, FakeCompletion())

    with pytest.raises(Interrupted):
        brief(job(), _running(database), client=client)

    assert client.calls == 1


def test_a_stop_under_an_upper_brief_stage_ends_it_with_no_more_calls(
    upper_db: tuple[Database, list[int]],  # noqa: F811
) -> None:
    database, _ = upper_db
    client = Stopping(database, upper.FakeCompletion())

    with pytest.raises(Interrupted):
        brief_upper(upper.job(), _running(database), client=client)

    assert client.calls == 1


def test_a_stop_under_a_condense_stage_ends_it_with_no_more_calls(
    packed_db: Database,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packed, "PACK_ITEMS", 1)
    client = Stopping(packed_db, Packing())

    with pytest.raises(Interrupted):
        condense(test_condense.job(), _running(packed_db), client=client)

    assert client.calls == 1


def test_a_pack_cut_by_the_stop_ends_the_condense_stage(
    packed_db: Database,  # noqa: F811
) -> None:
    client = Stopping(packed_db, Packing())

    with pytest.raises(Interrupted):
        condense(test_condense.job(), _running(packed_db), client=client)

    assert client.calls == 1
