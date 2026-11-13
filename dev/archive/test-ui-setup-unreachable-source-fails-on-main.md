# test_ui_setup unreachable-source test fails on main

`uv run pytest tests/server/test_ui_setup.py -k cannot_be_reached` fails on
main (checked on main and on the E067 branch, 2026-11-13): the setup page
answers 200 but its text lacks "cannot reach repository" for a path under
`tmp_path` that does not exist. The rest of the fast suite is green, so the fast
suite reads red for a reason unrelated to the epic in flight. Probably the git
reach check now accepts a missing local path, or the page words the refusal
differently.
- 2026-11-13 po: folded into E069 ticket 6.
