---
id: E074
title: model calls end cleanly when the server stops, a call times out or a reply is cut
priority: high
kinds: [backend]
depends_on: [E069]
outcomes: [O5]
journeys: [J3, J4]
waits_on: []
---

## Goal
An admin who stops `hrono serve` expects no `claude -p` left running and
billing for work nobody stores (bcreg E8). One slow claude-code call today
fails the whole job instead of leaving its item for the next run (E14), and
a reply cut at the output limit is stored as whole; the openai default of
4096 output tokens is too small for a brief.

## Build on
- research/claude-agent-sdk-lifecycle.md: closing the `query()` generator
  ends the CLI (stdin close, 5 s, SIGTERM, 5 s, SIGKILL); cancel through
  anyio scopes (the SDK's shield covers anyio cancel only) and await the
  call tasks about 25 s on shutdown; keep the SDK's atexit kill as backstop.
  Rejected: `ClaudeSDKClient.interrupt()` (keeps the process), killing pids
  ourselves.
- `src/hrono/llm/claude_code.py:187` maps `TimeoutError` to `LLMError`;
  raise `Unfinished` (the item stays pending) instead. Keep 300 s.
- Truncation per provider, refused with `Unfinished`: anthropic
  `stop_reason` in {max_tokens, model_context_window_exceeded}; openai
  `finish_reason` in {length, content_filter}; claude-code: add
  `stop_reason` to `_payload`, and refuse on it, on the "exceeded ... output
  token maximum" text, or on an empty result (probe the installed CLI with
  a tiny cap; the reporting is undocumented).
- openai default (`openai.py:46`) to 16000 like anthropic (anthropic stays
  under the 21333 non-streaming limit).
- Backlog: `archive/claude-code-stop-and-timeout.md`.

## Tickets

### 1 stopping the server ends its claude subprocesses
Done when:
- [ ] on the flask copy with one real claude-code call in flight (D22),
      Ctrl-C on `hrono serve`: no `claude` child of it left after 25 s,
      the item stays pending, the next start finishes it
- [ ] a test with a fake `claude` binary (`sleep`) asserts the pid is gone

### 2 a timed-out call leaves its item for the next run
Done when:
- [ ] a test provider that times out on one item leaves it pending while
      the job finishes the rest, and the job says one item was left

### 3 a reply cut at the output limit is never stored
Done when:
- [ ] a truncated reply is refused, per provider (anthropic, openai,
      openai-compatible, claude-code), test each; the failure names the
      item and the limit
- [ ] a brief on openai with no `max_tokens` set fits (default 16000)
- [ ] on an openai reasoning model (gpt-5, o-series) the judge's cap does
      not eat the verdict: no cap or a cap above its reasoning (test on
      the request body); `_cap_field` (`src/hrono/llm/openai.py:82`) reads
      the provider once per client, not a connection per request

## Out of scope
- Streaming for caps above 21333.

## Tried

## Log
- 2026-11-13 po: created from O5 and claude-code-stop-and-timeout.
- 2026-11-13 po: t3 gained E069 followups (reasoning-model cap, `_cap_field` per request).
