# claude-agent-sdk-lifecycle: cancel, timeout, token cap, stop reason

2026-11-13. Installed: claude-agent-sdk 0.2.165, anthropic 0.125.0 (read in `.venv`).
- Agent SDK Python ref: https://code.claude.com/docs/en/agent-sdk/python
- SDK transport source: https://raw.githubusercontent.com/anthropics/claude-agent-sdk-python/main/src/claude_agent_sdk/_internal/transport/subprocess_cli.py
- SDK local source: `.venv/.../claude_agent_sdk/_internal/client.py`, `types.py`
- CLI flags: https://code.claude.com/docs/en/cli-reference
- Env vars: https://code.claude.com/docs/en/env-vars
- Stop reasons: https://platform.claude.com/docs/en/api/handling-stop-reasons
- Models: https://platform.claude.com/docs/en/about-claude/models/overview
- OpenAI chat object: https://developers.openai.com/api/reference/resources/chat
- anthropic SDK `_base_client.py:768`, `_constants.py` (local)

## Answer
- Cancel: `query()` has no interrupt. Closing its async generator ends the
  CLI: `client.py` finally -> `inner.aclose()` -> `query.close()` ->
  transport `close()`: close stdin, wait 5 s, SIGTERM, wait 5 s, SIGKILL
  (about 20 s worst case). So cancelling the task that iterates `query()`
  reaps the subprocess. `close()` is shielded only against anyio
  cancellation, not raw asyncio cancel (its own docstring says so).
- Timeout: no option on `ClaudeAgentOptions`. Wrap in `anyio.fail_after`
  (hrono already does, `claude_code.py:280`), which raises `TimeoutError`
  after the generator is closed, so the CLI dies. Inner CLI timeouts go
  through `env` (`API_TIMEOUT_MS`, default 600000, header wait only).
- Output cap: no option field. Pass env var `CLAUDE_CODE_MAX_OUTPUT_TOKENS`
  via `ClaudeAgentOptions(env={...})`; CLI clamps it to the model cap.
  `claude -p` has no flag for it (only `--max-turns`, `--max-budget-usd`).
- Truncation: `ResultMessage.stop_reason: str | None` exists, but hrono's
  `_payload` drops it. How the CLI reports a cap hit is NOT documented
  (see Traps); a probe is needed.
- anthropic SDK: `response.stop_reason == "max_tokens"` is truncation;
  `model_context_window_exceeded` also means truncated; `refusal` is HTTP
  200. Streaming: only `message_delta` carries it.
- OpenAI-compatible: `choices[0].finish_reason == "length"` is truncation;
  `content_filter` is also incomplete; `tool_calls` and `stop` are normal.

## What to take
- O5 stop: on shutdown cancel every in-flight call task and `await` them
  with a bound above 20 s (5+5+5+5 in `close()`); do not exit the loop
  first. Keep the SDK's atexit `_kill_active_children` (SIGTERM) as the
  backstop; do not replace it. Source: subprocess_cli.py.
- Cancel with anyio (cancel scope / `fail_after`), not `Task.cancel()`, so
  the shield holds. If the worker is asyncio-only, wrap the call in
  `anyio.CancelScope` and cancel the scope. Source: same docstring.
- Do not `break` out of `async for message in query(...)`; docs warn of
  asyncio cleanup issues. Consume to the end or raise out of the loop.
- Timeout leaves the item: raise `Unfinished` for `TimeoutError`
  (`claude_code.py` currently maps it to `LLMError`; backlog E14). Keep
  300 s; a big judge prompt measured 32 s (`claude_code.py:85`).
- Cap for the judge (O2): claude-code: `env={"CLAUDE_CODE_MAX_OUTPUT_TOKENS":
  "<n>"}`. anthropic: `max_tokens` (hrono default 16_000, `client.py:32`).
  openai-compatible: `max_tokens` still works on compatible servers, but
  OpenAI marks it deprecated and o-series reject it; they want
  `max_completion_tokens`, which counts reasoning tokens too. Judge verdict
  is short: 1024-2048 is plenty for a verdict, raise only if it explains.
- Truncated reply refused (O5): one check per provider, raise `Unfinished`:
  anthropic `stop_reason in {"max_tokens","model_context_window_exceeded"}`;
  openai `finish_reason in {"length","content_filter"}`; claude-code
  `stop_reason == "max_tokens"` (add `stop_reason` to `_payload`) plus
  the "exceeded the output token maximum" result text, see Traps.
  Treat an incomplete `tool_use` block under `max_tokens` as truncated too.
- Defaults: openai-compatible 4096 (`openai.py:46`) is too small for brief
  output; align with anthropic's 16_000, still under the non-streaming
  limit below. Anthropic Sonnet/Opus/Haiku 5.x max output is 128K.
- Test with the fake provider returning `stop_reason="max_tokens"` /
  `finish_reason="length"`; test a stop by cancelling a call against a fake
  `claude` binary (`sleep`) and asserting the pid is gone within 25 s.

## Traps
- anthropic non-streaming: `_calculate_nonstreaming_timeout` raises
  `ValueError` ("Streaming is required...") when `3600*max_tokens/128000 >
  600 s`, i.e. `max_tokens > 21333`. A bigger judge/brief cap needs
  `.stream()`. Source: local `_base_client.py:768`.
- CLI truncation reporting is murky: community reports (not official docs,
  could not fetch; search results only) say a headless run can fail with
  result text "exceeded the 32000 output token maximum" naming
  `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, and another that `claude -p` can exit
  with `stop_reason: tool_use` and empty result on stream interruption
  (issue 40432, 69434 on claudeissues.com). Behaviour changed between
  versions. So: refuse on text match AND stop_reason AND empty `result`;
  probe the installed CLI with a tiny cap before building.
- `ProcessError.stderr` is the fixed text "Check stderr output for
  details"; real stderr only via `options.stderr` callback. Log through it.
- `max_budget_usd` is a client estimate and can overshoot; not a cap on
  tokens. `max_turns` hit gives `subtype="error_max_turns"` (hrono maps it).
- `API_TIMEOUT_MS` limits time to response headers only, not a streaming
  reply; it is not a call deadline. Stream idle watchdog default 300000 ms.
- Thinking tokens share the output cap (hrono sets a thinking budget on
  tool calls, `THINKING_BUDGET`): a low cap can be eaten by thinking.
  Reports: 31,999 default thinking on a 32K cap left ~769 tokens.
- `ClaudeSDKClient.interrupt()` ends a turn with `terminal_reason`
  `aborted_streaming`/`aborted_tools` but keeps the process alive; it is
  not a stop. Only streaming mode.

## Rejected
- `ClaudeSDKClient.interrupt()` for shutdown: leaves the CLI running.
- Killing pids ourselves: SDK already escalates SIGTERM -> SIGKILL and
  SIGTERM too early loses the session flush (SDK issue #625 in its source
  comments). Only as a last backstop.
- `max_budget_usd` as token cap: wrong unit, can overshoot.
- Passing `--max-tokens` via `extra_args`: no such CLI flag in the
  reference; use the env var.
