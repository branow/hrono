# tests/server/test_ui_setup.py unreachable-source test fails on main

`test_a_source_that_cannot_be_reached_is_refused_and_not_stored` fails on
main (e488e35) in the dev machine: the page returns 200 without
"cannot reach repository". Seen by E071 dev, 2026-11-13, in the fast suite.
Everything else in the fast suite passes (2279). It blocks a clean fast run.
