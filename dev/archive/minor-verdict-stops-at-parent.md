# A minor verdict rewrites only the parent, not the whole path up

Decided by the user 2026-11-13 (yes).

- Today: `src/hrono/summarize/propagate.py:341-346` calls `_climb` (up to
  `D_MAX` 5 levels) for any verdict other than `none`; minor and major
  differ only in drift points (`_DRIFT`, 1 vs 2).
- Seen: a one-section change costs 5-6% of a build (steps 1, 8, 11: $0.70,
  $0.62, $0.67), brief-upper 2 calls $0.40 of the $0.70; 10 of 13 small
  steps cost 5.1-17.2% (`docs/evaluations/2026-11-incremental/README.md:74-80`).
- Want: `minor` marks the leaf and its parent stale, no higher; `major`
  climbs as today. Docs (`docs/summarization.md`) say the rule.

(po 2026-11-13: folded into E069 ticket 2)
