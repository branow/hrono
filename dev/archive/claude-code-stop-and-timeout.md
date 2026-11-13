# A stopped server leaves claude processes running; one timeout fails the build

- E8 (`docs/evaluations/2026-10-bc-registries/findings.md:16-18`): stopping
  `hrono serve` leaves `claude -p` subprocesses running; their work is
  billed and thrown away. No shutdown handling in `src/hrono`.
- E14: `src/hrono/llm/claude_code.py:187` maps `TimeoutError` to a plain
  `LLMError`, not `Unfinished`, so one slow call fails the whole job
  instead of leaving the item for the next run.
- Also (E11, partly fixed): nothing in `src/hrono/llm` checks
  `stop_reason`, so a reply cut at the output limit is stored as whole;
  the openai default is still 4096 tokens (`openai.py:46`).

(po 2026-11-13: folded into E074)
