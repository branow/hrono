# E080 followups (qa r1)
- The CLI estimate says "about 1 model calls" when calls is 1 (`src/hrono/tree/commands.py:137`); fix: the same singular as the section word.
- A large CLI estimate prints "1000000 sections" and "roughly 2111434 s" unformatted (`src/hrono/tree/commands.py:137-139`); fix: thousands separators and seconds as a duration, like the tokens.
- `?sections=-5` answers 400 `bad-request` while `?sections=1000001` answers 422 `validation-error` (`src/hrono/server/trees.py:281`); fix: one code for both ends (`Query(ge=0, le=...)`) and say it in `docs/api.md:144`.
- `docs/api.md:145` leaves a short "and with 422 above 1,000,000). It" line; fix: reflow the paragraph at 80.
