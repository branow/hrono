# The test suite sometimes hangs near its end

Found by acceptance pass 3 (2026-11-14), a scoped pass on cb65521.

**What the user did.** In a fresh clone of main, with `uv sync` and the
three extras, ran the fast suite through the plugin's `heavy`:
`uv run pytest -n auto -q -m "not slow"`. Three hrono servers were
running on copies of stored trees, all idle.

**What happened.** The run printed 2504 dots (about 99%), then nothing
more until `heavy` killed it at 300 s (`fast-suite.txt`). Five more runs,
all with `-o faulthandler_timeout=60`, passed in 42-45 s each
(2500 passed, 4 skipped), so no traceback of the hang was caught. Pass 2
saw the same with the full suite: it stalled at 98% with idle workers
(`acceptance-2/full-suite-hung-1.txt`), and a rerun was green.

**What they expected.** The suite finishes inside its 90 s budget every
time, or a stuck test fails with a traceback, and the run does not wait
forever.

**Where it comes from.** Not known. A test that waits on a thread, a
server or a subprocess with no timeout is likely. Two ways to find it:
run with `-o faulthandler_timeout=60` until it hangs again, or add
pytest-timeout with a per-test bound so a stuck test fails and names
itself. Evidence: `dev/evidence/acceptance-3/fast-suite*.txt`.
