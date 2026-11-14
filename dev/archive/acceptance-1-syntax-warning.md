# The first command prints a SyntaxWarning

Found by acceptance pass 1 (2026-11-14), early pass on ef3498f.

**What the user did.** Fresh clone, `uv sync` per README, then the first
Quickstart command `hrono admin new-key --out hrono.key`.

**What happened.** Before the command's own output:

    src/hrono/summarize/pool.py:121: SyntaxWarning: invalid escape sequence '\ '
      job no longer ``proceed``\ s) still raises, so the op, and a composite op

It shows once per fresh install (until the .pyc is cached) and in the test
run's warnings.

**What they expected.** A clean first run.

**Where it comes from.** The docstring of `leaving` in
`src/hrono/summarize/pool.py:121` uses `\ ` in a non-raw string; make it a
raw docstring or reword ("no longer proceeds").
