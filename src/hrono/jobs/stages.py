"""A composite op's stages, recorded as they run.

``maintain`` and ``sync-tree`` run a dozen stages in-process, and until this
recorded nothing: a six-minute successful ``maintain`` showed "It reported
nothing", and a failed one showed one error string with no stage and no item.
The most expensive action in the product left no account of itself.

``Stages`` times each stage and keeps what it returned, and the op returns
``outcome()`` as its result. A stage that raises is re-raised as
``StageFailed``, which carries the stages that DID finish — the worker stores
them as the failed job's result — and names the stage and the item it was on.

The item comes from the exception itself: ``pool.mapped`` notes which item a
failed call was for (``ITEM`` note), so a condense that died on one section
says which section rather than "condense failed".
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from hrono.jobs import earlier, store

_logger = logging.getLogger(__name__)

ITEM = "item: "


class StageFailed(Exception):
    """A stage of a composite op raised; ``cause`` is what it raised."""

    def __init__(
        self,
        stage: str,
        item: str | None,
        cause: BaseException,
        outcome: Mapping[str, object],
    ) -> None:
        super().__init__(str(cause))
        self.stage = stage
        self.item = item
        self.cause = cause
        self.outcome = outcome


@dataclass(frozen=True)
class Done:
    """One finished stage: which, over what, how long, what it returned."""

    op: str
    over: str | None
    seconds: float
    result: Mapping[str, object] | None
    started: str
    ended: str

    def view(self) -> dict[str, object]:
        return {
            "op": self.op,
            "over": self.over,
            "seconds": round(self.seconds, 2),
            "started": self.started,
            "ended": self.ended,
            "result": None if self.result is None else dict(self.result),
        }


def _wall() -> str:
    """Now, as the UTC time the change journal can be compared with."""
    return datetime.now(UTC).isoformat()


class Stages:
    """The stages one run of a composite op has finished, in order.

    Mutable by nature — it is the run's log as it happens — and owned by the
    single call that creates it.
    """

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        report: Callable[[dict[str, object]], None] | None = None,
        earlier: dict[str, object] | None = None,
    ) -> None:
        self._clock = clock
        self._report = report
        self._earlier = earlier
        self._done: list[Done] = []

    @classmethod
    def for_job(cls, database: object, job_id: str) -> Stages:
        """The stages of a job's run, knowing what the runs before it did.

        A job run again after a restart keeps what the earlier runs did under
        ``earlier``, so its counts can be the whole job's (``jobs/earlier``).
        """
        return cls(
            report=recorder(database, job_id),
            earlier=earlier.carried(database, job_id),
        )

    def run[Made](
        self,
        op: str,
        call: Callable[[], Made],
        *,
        over: str | None = None,
        recorded: Callable[[Made], Mapping[str, object] | None] | None = None,
    ) -> Made:
        """Run one stage; record it, or raise ``StageFailed`` naming it.

        A stage that returns a mapping records it; ``recorded`` picks what to
        record from one that returns something else."""
        started = self._clock()
        began = _wall()
        self._tell({**self.outcome(), "current": {"op": op, "over": over}})
        try:
            made = call()
        except StageFailed:
            raise
        except Exception as exc:
            raise StageFailed(
                op, noted_item(exc) or over, exc, self.outcome()
            ) from exc
        if recorded is not None:
            result = recorded(made)
        else:
            result = made if isinstance(made, Mapping) else None
        self._done.append(
            Done(op, over, self._clock() - started, result, began, _wall())
        )
        self._tell(self.outcome())
        return made

    def _tell(self, so_far: dict[str, object]) -> None:
        """Pass the run so far to whoever watches it; never fail the run."""
        if self._report is None:
            return
        try:
            self._report(so_far)
        except Exception:
            _logger.exception("could not record a stage's progress")

    def total(self, key: str) -> int:
        """``key`` added up over every finished stage's result, nested too."""
        return sum(_sum_key(done.result, key) for done in self._done)

    def outcome(
        self, extra: Mapping[str, object] | None = None
    ) -> dict[str, object]:
        """The result to store: what the op reports, and every stage."""
        return {
            **(dict(extra) if extra else {}),
            "stages": [done.view() for done in self._done],
            **({"earlier": self._earlier} if self._earlier else {}),
        }


def _sum_key(value: object, key: str) -> int:
    """The counts named ``key`` in a result, at any depth (booleans are not)."""
    if not isinstance(value, Mapping):
        return 0
    return sum(
        _sum_key(inner, key)
        if isinstance(inner, Mapping)
        else int(inner)
        if name == key
        and isinstance(inner, int)
        and not isinstance(inner, bool)
        else 0
        for name, inner in value.items()
    )


def recorder(
    database: object, job_id: str
) -> Callable[[dict[str, object]], None]:
    """A ``report`` that stores the run so far on its job row, so the run's
    page shows each stage as it starts and ends rather than at the end."""

    def report(so_far: dict[str, object]) -> None:
        with database.write() as conn:  # type: ignore[attr-defined]
            store.note_progress(conn, job_id, json.dumps(so_far))

    return report


def note_item(exc: BaseException, item: str) -> None:
    """Say on a failure which item it was for (the first note wins)."""
    if noted_item(exc) is None:
        exc.add_note(ITEM + item)


def noted_item(exc: BaseException) -> str | None:
    for note in getattr(exc, "__notes__", ()):
        if isinstance(note, str) and note.startswith(ITEM):
            return note.removeprefix(ITEM)
    return None
