# The serve terminal prints a traceback while the embedding model loads

From acceptance pass 1 of 2026-11-15
(`dev/acceptance/2026-11-15-1233-1.md`).

**What the user did.** The admin started `hrono serve` on a copy of the
flask bench tree. In a second terminal they ran `hrono recall flask "how
does flask route a request to a view"` a few times in the first minute.

**What happened.** The CLI said "the embedding model is still loading
(sentence-transformers/all-MiniLM-L6-v2); recall will answer once it is
in memory". That is clear. But for each of those requests the server
terminal printed `unavailable` and then a full Python traceback of about
40 lines, ending in `hrono.errors.Unavailable: the embedding model is
still loading ...`. A first use printed 4 of them.

**What they expected.** A server that is warming up says so in one line,
or prints nothing beyond the access log. A traceback reads as a crash,
and it hides real errors in the same log.

**Where it comes from.** `src/hrono/server/errors.py`,
`_handle_app_error`, logs every `AppError` with a status of 500 or more
at error level with `exc_info`. That includes `Unavailable` (503), which
is an expected state, not a fault.
