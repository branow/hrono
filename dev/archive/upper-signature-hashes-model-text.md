# Upper briefs are rewritten without the judge when a lookup leaf is re-briefed

- Cause (code, 2cec2b1): an upper node's `member_signature`
  (`src/hrono/summarize/briefs.py:56-58`) hashes `outside()` (`:488`),
  which includes the model-written `brief_uses` statements and the outside
  leaves' opening lines. `store_uses` rewrites those on every leaf re-brief,
  so every upper brief on either side of each relation goes stale, even
  when the leaf's verdict was `none`. No judge call decides it.
- Seen: webERP t2, 5 changed files rewrote 65 briefs (51 leaves), $35.35,
  59% of the build; brief-upper $6.17 plus insights re-reviews of the
  rewritten uppers $7.64 (`docs/evaluations/2026-11-weberp/README.md:91-101`).
- Expected: sign over the relations themselves (file and its content
  hash), not over model text; an unchanged relation rewrites nothing.
- Also: a rewrite with no real change loses facts at random
  (`docs/evaluations/2026-10-defines-uses/README.md:1107-1109`), so this is
  a quality risk too.

(po 2026-11-13: folded into E068 ticket 2)
