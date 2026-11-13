# The judge runs one call at a time; its token cap never reaches claude-code

- Serial: `src/hrono/summarize/propagate.py:90` loops topics in order and
  `:270` takes the 3 votes in order. bcreg sync 0: 21 judge calls took
  533 s, about 25 s each, while other stages ran 8 at a time
  (`docs/evaluations/2026-10-bc-registries/README.md:191-193`).
- Cap: `_JUDGE_MAX_TOKENS = 16` (`propagate.py:53`) goes in the model
  params, but `src/hrono/llm/claude_code.py` `_options` (196-222) never reads
  params. bcreg sync 0's judge wrote 49,765 output tokens over 21 calls
  (about 2,370 per one-word verdict). Measure today's count before fixing.
- Expected: judge calls on the same pool brief uses; the cap passed to
  every provider.

(po 2026-11-13: folded into E069 tickets 3-4)
