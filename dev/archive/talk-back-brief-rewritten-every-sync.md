# A brief flagged as talk-back is rewritten on every sync, forever

- Seen: `docs/evaluations/2026-11-incremental/README.md:89-90, 110-115`.
  Leaf 13 is re-briefed on every sync, the 3 no-change syncs included
  (steps 3, 5, 17): $0.13 each, a floor on every sync.
- Cause: `src/hrono/summarize/briefs.py:98-115` `_rewritable` settles
  `COPIES` and a still-raised `ECHOES`, but retries a talk-back with no
  limit; same members, prompt and model talk back again.
- Expected: settled like `ECHOES` after the retry fails (the condense twin
  was fixed in 768c87c, `tree/update.py:174`); Health still lists it.

(po 2026-11-13: folded into E068 ticket 3)
