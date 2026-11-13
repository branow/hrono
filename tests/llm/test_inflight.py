"""Cancelling the calls in flight must reach every one and never raise."""

from __future__ import annotations

import asyncio

from hrono.llm import inflight


def test_a_call_whose_event_loop_closed_does_not_stop_the_others() -> None:
    closed = asyncio.new_event_loop()
    closed.close()
    reached: list[str] = []

    # call_soon_threadsafe on a closed loop raises RuntimeError: the call
    # ended between the registry's snapshot and its cancel
    with (
        inflight.registered(lambda: closed.call_soon_threadsafe(print)),
        inflight.registered(lambda: reached.append("second")),
    ):
        assert inflight.cancel_all() == 2

    assert reached == ["second"]
