# The suite hangs when a test writes on the app's connection while its job worker polls it

Acceptance pass 2, 2026-11-15, main e702732.

## What the user did
On a fresh clone, ran the fast suite six times
(`uv run pytest -q -n auto -m "not slow"`) and the full suite twice
(`uv run pytest -q -n auto`), each through the plugin's `heavy`.

## What happened
Two of eight runs hung at about 97% and never ended: fast run 4 was
killed at 280 s, full run 1 at 580 s. The other six were green (fast
42-48 s, full 51 s). The 60 s per-test bound from E079 did not fire
either time. The 90 s `faulthandler_timeout` dump did, and the run kept
waiting after it.

Evidence: `dev/evidence/acceptance-2-2026-11-15/fast-suite-4.txt` and
`full-suite.txt`.

## What they expected
Every run ends inside the 90 s budget, and a stuck test fails with its
name (E079's goal).

## Where it comes from
Both dumps have the same shape:
- the test thread writes through the app's own connection:
  `src/hrono/cluster/store.py:458` (`add_leaf_node`) from the `two_trees`
  fixture in `tests/registry/test_removal.py` (via
  `tests/registry/test_delete_impact.py:59`), and
  `src/hrono/cluster/store.py:346` (`move_child`) from
  `tests/server/test_surgery.py:698`
  (`test_a_reparented_node_survives_the_pipeline`);
- at the same moment the app's job worker, started by the `TestClient`
  lifespan over that same connection, sits in
  `src/hrono/jobs/store.py:88` (`has_runnable`, from
  `jobs/worker.py:271` `_claim`).

The tests hand `create_app(connection=conn)` a connection and keep
writing on it from the test thread, outside the app's read/write lock.
The two threads wait on each other inside SQLite's C code, where the
signal-method timeout cannot reach. A fix at the cause: tests write
through the app's own lock (or a second connection), or the worker is not
started where the test drives the connection directly. A `faulthandler`
`exit_on_timeout` (or a session-level bound) would at least end the run.
Other tests that pass `connection=` to `create_app` and then write on it
are likely to share the risk.
