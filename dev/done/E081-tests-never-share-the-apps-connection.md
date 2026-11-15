---
id: E081
title: the suite ends every run; no test writes on the connection the app's worker reads
priority: high
kinds: [infra]
depends_on: []
outcomes: []          # quality bar: fast suite under 90 s, full suite green
journeys: []
waits_on: []
---

## Goal
A maintainer, and every later epic's dev and qa, runs the suite and it
ends every time. Today 2 of 8 runs hung at about 97% and never ended
(acceptance 2026-11-15 pass 2); E079's 60 s signal bound did not fire,
because the wait is inside SQLite's C code. Both dumps show the cause: a
test hands `create_app(connection=conn)` a connection, then writes on
that same `conn` from the test thread, outside `Shared`'s lock, while the
app's job worker polls it (`jobs/store.py:88` `has_runnable`). About 49
test files follow this pattern. Doing nothing: every gate can stall, and
E079's goal stays unmet.

## Build on
- The cause and the stacks: `dev/backlog/acceptance-2-suite-hangs-on-shared-connection.md`
  (folded here) and `dev/evidence/acceptance-2-2026-11-15/fast-suite-4.txt`,
  `full-suite.txt`. The two seen: the `rig`/`two_trees` fixtures of
  `tests/registry/test_removal.py` (via `test_delete_impact.py:59`) and
  `tests/server/test_surgery.py:698`.
- `Database.adopt` / `Shared` (`src/hrono/db/database.py:113`): the app
  already lends an injected connection one thread at a time; the tests are
  what bypass it. The `_warm_query_encoder` docstring in
  `server/app.py` names the same hazard.
- Recommended fix: the test writes on its own second connection to the
  same file (`open_database(tmp_path / "hrono.db")` twice), the way the
  real app and its CLI clients never share one connection. Done in the
  shared fixtures (`tests/conftest.py` and each package's `rig`), so most
  test bodies do not change. Alternatives dev may take with a reason in
  the Log: test writes through `app.state.db.write()`; or a fixture that
  does not start the worker where the test drives the connection itself.
  Rejected: a higher bound; retrying; product code changes for tests.
- A backstop for what no signal reaches: `faulthandler.dump_traceback_later(
  <bound>, exit=True)` armed per test from a conftest hook, so a native
  wait kills the xdist worker and xdist reports the test by name.

## Tickets

### 1 the hang reproduces on demand
Change: a stress test (marked `slow`, or a scratch kept under
`dev/evidence/E081/`) that runs the shared-connection pattern of the two
dumps in a loop until it hangs, so the fix is shown to bite.
Done when:
- [ ] at main e702732 the stress hangs (or is killed by the ticket-3
      backstop) in at least 1 of N tries, N in the Log; its stack matches
      the acceptance dumps
- [ ] if it cannot be made to hang in 30 minutes of tries, the Log says
      so, and tickets 2 and 3 still go ahead

### 2 no test writes on the connection the app's worker reads
Change: every test that passes `connection=` to `create_app` and writes
on it while the app runs gets its writes onto a second connection (or the
alternative chosen above). A guard test fails when a new test does it.
Done when:
- [ ] a grep listed in the Log shows 0 tests that write on the injected
      connection while its `TestClient` is open (the list of files changed
      in the Log)
- [ ] the ticket-1 stress, run the same N tries on the branch, never hangs
- [ ] a guard (a test or a fixture check) fails on a scratch test that
      writes on the injected connection inside the `TestClient`; it is
      named in CONTRIBUTING.md next to the suite commands

### 3 a wait in native code still ends the run with the test's name
Change: arm `faulthandler.dump_traceback_later(..., exit=True)` per test
(a little over the 60 s bound), so a C-level wait ends that xdist worker
and the run reports it by name.
Done when:
- [ ] a scratch test that blocks in native code (for example a second
      connection holding `BEGIN EXCLUSIVE` while the test writes with a
      long `busy_timeout`, or `time.sleep` with signals blocked) makes
      `uv run pytest -n auto -m "not slow"` end within 120 s, naming that
      test, with its stack in the output; the rest green
- [ ] 30 fast-suite runs in a row on a clean clone each finish under
      90 s, 0 hangs, with three idle `hrono serve` on bench copies beside
      them; 5 full-suite runs green; times in the Log and
      `dev/evidence/E081/`

## Out of scope
- Making the suite faster than its budget.
- Copy minors in `backlog/E080-followups.md` (another area).

## Tried
- E079: pytest-timeout 60 s, signal method. Bounds Python waits only; a
  wait inside SQLite's C code is never interrupted (acceptance 2 pass 2).
- `faulthandler_timeout = 90`: prints stacks, the run keeps waiting.

## Log
- 2026-11-15 po: created from acceptance 2026-11-15 pass 2's one gap (D49).
- 2026-11-15 dev r1: started, branch epic/E081 from 1aaaf5b.
- dev r1 t1 (bc2a8a3): tests/server/test_shared_connection_stress.py (16 params, 10 apps each, 400 `_topic` writes on the injected conn). At main 1aaaf5b, `-n 8`: hung 3 of 3 tries (>=50 s stall, stack `has_runnable` vs `add_leaf_node`, same as acceptance dumps); evidence dev/evidence/E081/stress-main-hang-*.txt. Plain loops (one process, raw inserts) never hung in 8 tries: the race needs the xdist load.
- dev r1 t2 (9762c9c): alternative taken: autouse fixture in tests/conftest.py swaps `hrono.server.app.Database` for `tests/app_connection.OwnConnection`, whose `adopt` opens a second connection to the same file; all 66 files using `connection=` covered with no body change. 4 tests needed change: test_startup (marker adopts_raw_connection), test_ui_home and test_ui_graph_overlays (trace `of(conn)`), test_ui_upgrade (uncommitted DELETE now committed). Branch: stress 10 of 10 pass. Guard tests/server/test_app_connection.py; mutation (raw forced) fails it and the stress then ends 3 of 3 by the backstop naming the test. Writes on the injected conn can no longer reach the app's handle, so a scratch writing test passes by design; the guard checks the wiring. CONTRIBUTING updated; stale app.py docstring fixed.
- dev r1 t3 (9762c9c): pytest `faulthandler_timeout = 75` + `faulthandler_exit_on_timeout = true` + `--max-worker-restart=0` (xdist otherwise reruns the crashed test per restart, 75 s each). Scratch test (EXCLUSIVE lock + 3600 s busy timeout) inside the fast suite: run ended in 110 s, "worker crashed while running ...test_scratch_native_wait", stack printed, 2519 passed; scratch removed. Fast suite 7 runs on the branch: 45-49 s, 0 hangs. NOT run: 30 runs on a clean clone with idle serves, 5 full-suite runs.
- 2026-11-15 qa r1 (9762c9c): pass. Clean clone, 3 idle hrono serve on bench copies: 30 fast-suite runs green, pytest 46-56 s (wall 48-62 s, load 14-27), 0 hangs; 5 full-suite runs green, 54-61 s (dev/evidence/E081/qa-fast-30-runs.txt, qa-full-5-runs.txt). Reran test_app_connection + stress (18 pass). Mutation: OwnConnection forced to raw adopt fails the guard and the stress hangs, ended at 76 s by the faulthandler backstop naming the test. T2 guard deviation (wiring check, not a scratch-write check) accepted: writes on the injected conn are harmless now. No fixes. Followups: dev/backlog/E081-followups.md.
- 2026-11-15 po review (9762c9c): accept. Every Done when met (hang 3 of 3 at main, 0 on the branch; guard plus mutation; backstop ends a native wait in 110 s naming the test; 30 fast runs 46-56 s, 5 full green). The guard deviation stands: writes on the injected connection can no longer reach the app. qa's four minors stay in backlog/E081-followups.md.
- merged at 0cf3aa1
