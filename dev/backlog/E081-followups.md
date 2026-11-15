# E081 followups (qa r1)

- The stress test runs in the fast suite at about 2 s per case, 16 cases (about 32 worker-seconds a run), and only bites when the wiring is undone, which `test_app_connection.py` already catches; `tests/server/test_shared_connection_stress.py:29`: mark it `slow` or cut it to 4 batches.
- CONTRIBUTING says "A test marked for more than 60 s must also raise `faulthandler_timeout`", but that is an ini option for the whole run, not a per-test mark; `CONTRIBUTING.md:59`: say to raise it in `pyproject.toml` (or `-o faulthandler_timeout=`).
- `_own[id(connection)]` is overwritten when one test calls `create_app(connection=conn)` twice with the same `conn`, so `reset()` never closes the first connection the app opened; `tests/app_connection.py:36`: keep a list per id and close all of them.
- The guard is named in the Tests rules, not next to the suite commands that the T2 Done when asked for; `CONTRIBUTING.md:203`: add one line beside the suite commands at line 50.
