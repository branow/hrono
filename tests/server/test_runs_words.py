"""Words a run page builds from data, read in Ukrainian and in English."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from hrono.server import i18n, outcome
from hrono.server.failures import explain
from hrono.server.ui.spend import describe


@pytest.fixture
def uk() -> Iterator[None]:
    token = i18n._current.set("uk")
    yield
    i18n._current.reset(token)


def _view(usd: float) -> dict[str, object]:
    return {
        "calls": 1,
        "failed": 0,
        "model_seconds": 1.0,
        "tokens": {"input": 1, "output": 1},
        "cost": {"billing": ["metered"], "metered": {"usd": usd}},
    }


def test_a_failed_review_names_its_topic_once_in_ukrainian(uk: None) -> None:
    failure = explain(
        "llm-error",
        "boom",
        {"stage": "review", "item": "review of topic 18"},
    )

    assert failure.item == "перегляді теми 18"
    assert failure.names_stage  # the page says the stage once, not twice


def test_a_failed_review_in_english_keeps_its_item() -> None:
    failure = explain(
        "llm-error", "x", {"stage": "review", "item": "review of topic 18"}
    )

    assert failure.item == "review of topic 18"
    assert failure.names_stage


def test_a_batch_item_does_not_name_its_stage() -> None:
    failure = explain(
        "llm-error", "x", {"stage": "condense", "item": "sections a, b"}
    )

    assert not failure.names_stage


def test_health_and_monitor_counts_read_in_ukrainian(uk: None) -> None:
    said = outcome.read(
        {"waiting": 2, "misfits": 5, "stale": 4, "measured": 100}
    ).did

    assert said
    assert not any(
        word in line for line in said for word in ("stale", "measured")
    )


def test_a_sub_cent_spend_reads_less_than_a_cent() -> None:
    assert describe(_view(0.003))["paid"] == "<$0.01"  # type: ignore[index]
    assert describe(_view(0.0))["paid"] == "$0.00"  # type: ignore[index]
    assert describe(_view(1.5))["paid"] == "$1.50"  # type: ignore[index]
