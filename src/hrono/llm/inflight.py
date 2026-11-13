"""The calls in flight, so a stopped server can end them.

A ``claude-code`` call is a subprocess that bills for as long as it runs. When
the server stops, the calls it started must end with it: their answers have
nowhere to be stored. Each call registers a function that cancels it and
removes it again when it ends; ``cancel_all`` runs every one that is
registered. It sets no flag: what keeps the op from starting more calls is its
job leaving ``running`` (``Worker.stop``).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress

_lock = threading.Lock()
_live: list[Callable[[], None]] = []


@contextmanager
def registered(cancel: Callable[[], None]) -> Iterator[None]:
    """Hold ``cancel`` in the registry for as long as the call runs."""
    with _lock:
        _live.append(cancel)
    try:
        yield
    finally:
        with _lock, suppress(ValueError):
            _live.remove(cancel)


def cancel_all() -> int:
    """Cancel every call in flight; how many were asked to stop."""
    with _lock:
        cancels = list(_live)
    for cancel in cancels:
        # a call whose event loop has just closed has nothing left to cancel;
        # it must not keep the others, or the server's shutdown, from going on
        with suppress(RuntimeError):
            cancel()
    return len(cancels)
