# flaky: tests/server/test_ui_setup.py::test_a_source_that_cannot_be_reached_is_refused_and_not_stored

Found by E068 qa, 2026-11-13. Fails alone and on main (0c837b6) as well as
on epic/E068: the setup page comes back 200 without "cannot reach
repository", so the unreachable source is no longer refused (or the check
now passes in this environment, e.g. the test URL resolves). Not caused by
E068. Fix: find why the reachability check accepts the test's URL and make
the test use a source that cannot be reached offline.
