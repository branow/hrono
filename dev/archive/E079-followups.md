# E079 followups (qa, 2026-11-15)

- The `signal` timeout fires only when the main thread returns to Python; a test stuck inside C code (a native call that never yields) would still hang with no stack. Add `faulthandler_timeout = 90` beside `timeout` in `pyproject.toml:123` so such a hang at least dumps every thread's stack.
- `dev/PROJECT.md` Gate line "measured 54 s, 2070 tests, 2026-11-02" is stale: the fast suite is 2500 tests in 42-55 s (E079 runs, 2026-11-15). Update the numbers.
