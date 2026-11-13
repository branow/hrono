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
- 2026-11-13 dev: round 1 start, tickets 1-3.
- 2026-11-13 dev r1: t1 f2fbe71 (Worker.stop releases the running job and cancels calls in flight via llm/inflight; real drive on flask copy: brief job in flight, SIGINT, serve exited in 7 s, claude child gone, job pending attempts 0, restart finished it; mutations: drop store.release, drop scope.cancel, both fail tests).
- 2026-11-13 dev r1: t2 8e2e067 (Interrupted(Unfinished) on timeout; condense leaves the section, outcome `left`; real stub-claude drive in test_packed; mutations: drop except Interrupted, drop LEFT skip fail).
- 2026-11-13 dev r1: t3 0ddc574 (CUT per provider, openai default 16000, reasoning floor 25000, provider cached per client; CLI probe with CLAUDE_CODE_MAX_OUTPUT_TOKENS=30: is_error true, subtype success, terminal_reason api_error, text "exceeded the 30 output token maximum"; real drive: served with that env, brief job failed llm-unfinished, no brief stored; 8 mutations fail tests). Brief/upper stages still fail the job on a timeout (only condense leaves items): not built.
- 2026-11-13 qa r1: pass at 18257fc. Drove on flask copies: real claude-code brief in flight then SIGINT, SIGTERM and double Ctrl-C (serve out in 5-7 s, claude child gone at exit and after 25 s, job pending attempts 0, restart finished it); real CLI cut with CLAUDE_CODE_MAX_OUTPUT_TOKENS=30 (llm-unfinished, briefs unchanged); condense with a stub claude that never answers one section (300 s timeout: condensed 2, left 1, no refusal, run page says it in en and uk, next run condensed it; stop mid-call left the job pending); anthropic, openai gpt-5 and gpt-4.1, openai-compatible through fake endpoints (each refused llm-unfinished naming the cap 16000/25000, request bodies max_tokens/max_completion_tokens right, briefs unchanged). Spent 10 real brief calls (D22 limit; 4 by a drive whose model PUT failed). Mutations re-run: drop store.release, drop _was_cut, both fail. Fixed 090ef19 (an insights extend call cut off stored a pass, topic never due again) and 18257fc (architecture overstated which stages leave items). Live cut on a real openai/anthropic key is a human check. Full suite green (fast 2316 + slow 186). Followups: dev/backlog/E074-followups.md.
- 2026-11-13 po: reject at 18257fc for one round (D33). O5 says a timeout leaves the item instead of failing the job; brief and upper (most calls) still fail the run. Fix on this branch, each with a test that fails without it: (1) brief and upper catch `Interrupted` per topic, leave it stale, report `left: N` like condense (`summarize/brief.py:238`, `brief_upper.py:145`, `pool.py:100`), drive one stub-claude timeout in a brief job; (2) `inflight.cancel_all` suppresses `RuntimeError` per cancel so `Worker.stop` still joins and closes the db (`llm/inflight.py:38`); (3) a stop during sync or maintain is not logged as failed: check `exc.__cause__` for `Interrupted` (`jobs/worker.py:301`); (4) the claude-code cut message gives the result text only, no `success` (`llm/claude_code.py:341`); (5) `hrono jobs watch` and `jobs get` print the counted outcome lines, "1 section left for the next run" included; (6) the text-model probe sends `max_completion_tokens` with room to answer to provider `openai`, so gpt-5 and o-series register (`registry/validation/model_validation.py:211`).
- 2026-11-14 dev: round 2 start, fixes 1-6 (O5 reject, D33).
- 2026-11-14 dev r2: O5 fixes 6424c40 (probe max_completion_tokens 2000 for openai), e771ce4 (brief/upper leave a timed-out topic stale, topics_left; real SDK + stub claude that never answers in test_brief_timeout), 8ac055d (cancel_all suppresses RuntimeError), 7effb59 (cut message), aa17dae (stop under StageFailed not logged failed), 8f98f01 (jobs watch/get print outcome lines; uk string), docs 0e424bf 4615408. Mutations: leaving() catching other exception fails both brief tests; probe provider check, cancel_all suppress, _interrupted to isinstance, _say_outcome emptied, each fail their test. Fast suite 2332 passed. Live served drive on the flask copy not run (token read denied by classifier).
- 2026-11-14 qa r2: pass at 8554b4a. Reran dev's tests (136 passed). Served the flask copy with a stub claude on PATH (0 real calls): brief job with one topic's call hanging, 300 s timeout, succeeded, 15 briefs, 1 topic left (old brief kept, still stale), jobs watch and jobs get print the line, next run briefed it in 1 call. SIGINT during a sync's brief stage at e771ce4 FAILED: the stage polled its own job id (sync-brief, no row), leaving() turned the cut call into a left topic, 4 new claude calls started after Ctrl-C and serve outlived its 25 s wait by 5 min. Fixed d091507 (stages poll the worker's job; a call the stop cut re-raises, so the composite ends) with test_stop_in_a_stage.py (4 tests; both halves mutated, each fails), 0e07f2e (rollup test claims its run), 9f94fce (architecture: a stop ends the op). Redriven: serve out in 6 s, no claude child, no new call, job pending attempts 0, no 'job failed'; restart finished the sync, brief stage left 1 topic. Fixed 8554b4a: jobs get/watch also print a sync's stage lines (the sync's own counts hid the topic left), README. Run page en/uk shows the line; ui-check 1280/390 light/dark clean. Mutation re-run: _interrupted to isinstance fails the composite test. Full suite green (2531). Followups: dev/backlog/E074-followups.md.
- 2026-11-14 po: accept at 8554b4a. O5 holds: Ctrl-C ends claude children and leaves the job pending (sync stages included, d091507); a timed-out call leaves its section or topic stale and the job finishes, CLI and run page say so; cut replies refused per provider. qa round-2 followups folded (D35): adopt re-brief of a left topic and its stub test to E072 t6, sync outcome totals and uk `stale`/`measured` to E073 t1 and t4.
- merged at main 58acfeb
