# A mechanical change (format, lint, typing) rewrites no brief

Decided by the user 2026-11-13 (yes). Build after
`upper-signature-hashes-model-text.md` and `lookup-judge-sees-whole-file.md`,
then measure again.

- Seen: streamlink step 6 (linter upgrade) 23 major / 8 minor / 1 none,
  51.4% of a build; step 16 (type-checker upgrade) 23 / 11 / 1, 56.6%.
  Over 18 steps 86 major, 36 minor, 10 none of 132
  (`docs/evaluations/2026-11-incremental/README.md:39-56`).
- Want: the judge can answer that a change is mechanical (behaviour,
  names and contracts the brief states are unchanged); such a verdict
  rewrites nothing, like `none`, and is logged as its own word.
- Check: replaying steps 6 and 16 costs a small part of what it did.

(po 2026-11-13: folded into E070)
