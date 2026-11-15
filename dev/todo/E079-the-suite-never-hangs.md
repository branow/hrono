---
id: E079
title: the test suite finishes every run, and a stuck test fails with its name
priority: high
kinds: [infra]
depends_on: []
outcomes: []          # quality bar: fast suite under its 90 s budget
journeys: []
waits_on: []
---

## Goal
A maintainer (and every later epic's dev and qa) runs the fast suite and
it ends inside its 90 s budget every time. Today 1 run in 6 hung at about
99% with idle workers until killed at 300 s (acceptance 3), and the full
suite did the same once in pass 2. No traceback was caught, so nobody
knows which test waits. Doing nothing: every later epic's gate can stall,
and "the rerun was green" hides a real wait on a thread, server or
subprocess.

## Build on
- pytest-timeout (https://github.com/pytest-dev/pytest-timeout), a dev
  dependency added with `uv add --dev`: a per-test bound in
  `[tool.pytest.ini_options]`, with `timeout_method = "thread"` so the
  stuck test dumps every thread's stack and names itself. Works with
  xdist. Rejected: only `faulthandler_timeout` (dumps stacks but the run
  still waits forever).
- The hang evidence: `dev/evidence/acceptance-3/fast-suite*.txt`,
  `dev/evidence/acceptance-2/full-suite-hung-1.txt`, and
  `dev/backlog/acceptance-3-suite-hangs-near-end.md` (folded here).
- Lesson (global lessons.md:44): a stall at 98-99% must leave a traceback
  and a fixed bug, never "the rerun was green".

## Tickets

### 1 a stuck test fails within its bound and names itself
Change: add pytest-timeout with a per-test bound (60 s for the fast suite;
`slow` tests may set their own higher mark) and the thread method. Say the
bound in CONTRIBUTING.md where the suite commands are.
Done when:
- [ ] a scratch test that sleeps forever (not committed) makes
      `uv run pytest -n auto -m "not slow"` fail within 70 s with that
      test's name and a stack in the output
- [ ] the fast and full suites are green with the bound, and no committed
      test needed a higher bound to pass

### 2 find the waiting test and make it end
Change: run the fast suite on a clean clone of the branch in a loop (with
the bound from ticket 1) until a timeout names the test, or 30 runs pass.
Fix the wait at its cause (a join, a server shutdown, a subprocess or a
queue read with no timeout), not by raising the bound. Look first at tests
that start a uvicorn server, a worker thread or a stub `claude` process.
Done when:
- [ ] the test that hung is named in the epic Log with its stack (in
      `dev/evidence/E079/`), and its wait now has a bound or an end
- [ ] 30 fast-suite runs in a row on a clean clone each finish under 90 s,
      0 timeouts, with three idle `hrono serve` processes on copies of
      stored trees running beside them (the acceptance 3 conditions)
- [ ] 5 full-suite runs in a row are green
- [ ] if no run hangs in 30, the Log says so with the run times, and the
      bound from ticket 1 stays so the next hang names itself

## Out of scope
- Making the suite faster than its budget.
- The copy minors in `backlog/E078-followups.md` (another area).

## Tried
- Reruns with `-o faulthandler_timeout=60` (acceptance 3): five green runs,
  no stack caught.

## Log
- 2026-11-14 po: created from acceptance pass 3's one gap (D47).
- 2026-11-15 po: plan approved again (500k tokens); started.
