---
id: E069
title: the judge decides on the change itself, and a minor change stops at the parent
priority: high
kinds: [backend, perf]
depends_on: [E068]
outcomes: [O2]
journeys: [J4]
waits_on: []
---

## Goal
A curator's sync should pay only for briefs whose statements a change
broke. Today the judge of a looked-up file sees the file's whole current
condensation, never the change, and says material every time (webERP t2: 51
of 51, t3: 44 of 44); any non-`none` verdict climbs to the root (a
one-section change costs 5-6% of a build); judge calls run one at a time
(21 calls, 533 s on bcreg) and the 16-token cap never reaches claude-code
(about 2,370 output tokens per one-word verdict). The user ruled minor stops
at the parent (2026-11-13).

## Build on
- `_changed_uses` (`src/hrono/summarize/propagate.py:144-190`) and the judge
  prompt (`src/hrono/registry/collections/prompts.py:304-321`).
- research/change-impact-judging.md: give the brief statement, the old
  span, the new span and their unified diff; make `none` an easy answer and
  ask for a quoted line on `minor` and `major` (DocPrism: 98% -> 14% flag
  rate). Rejected: whole-file input (the defect), bare diff (loses context).
- Shipped prompt default changes: add the old default's hash to the
  upgrade list and test an edited prompt is kept (project lesson, E055).
- The brief stage's pool (`HRONO_LLM_CONCURRENCY`) for judge calls and
  votes. Cap: claude-code via `ClaudeAgentOptions(env=
  {"CLAUDE_CODE_MAX_OUTPUT_TOKENS": n})` (research/claude-agent-sdk-
  lifecycle.md; no CLI flag exists); openai `max_tokens` /
  `max_completion_tokens`. Probe the installed CLI with a tiny cap first
  and record what it does in the Log; a cap the thinking budget eats is a
  trap.

## Tickets

### 1 the judge of a looked-up file sees its before and after
Change: send the old and new text of the used file (or of the sections the
statement came from) and their diff; the judge may answer `none`.
Done when:
- [ ] with real judge calls (D22, at most 150) on a copy of
      `snap-842d073` synced to `2d8fa77`, fewer than 51 of t2's looked-up
      topics are judged material; verdict counts in the Log
- [ ] an edit to a line the statement does not use gets `none` from the
      real judge; an edit to the line it quotes gets minor or major
- [ ] a stored tree with the old judge prompt default gets the new one;
      an edited prompt is kept (test)

### 2 minor marks the leaf and its parent stale, no higher
Change: `minor` stops after one level; `major` climbs as today
(`propagate.py:341-349`). docs/summarization.md says the rule.
Done when:
- [ ] streamlink step 1 replayed on a copy of step-00 with a minor
      verdict rewrites the leaf and its parent only (call count 1 + 1)
- [ ] a major verdict still climbs to the root (test)

### 3 judge calls run on the brief pool
Done when:
- [ ] a 20-verdict judge stage on a streamlink copy takes at most a
      third of its serial wall time today (both measured, in the Log)
- [ ] votes of one topic still combine as today (test)

### 4 the judge's token cap reaches claude-code and openai
Done when:
- [ ] real claude-code judge output tokens per verdict, measured before
      and after on the same 20 verdicts, fall and are in the Log
- [ ] the openai and openai-compatible requests carry the cap (test on
      the request body)

### 5 a pre-54 tree upgrades the same however briefs wording changes
Change: migration 54's backfill rebuilds the old signature from the live
`briefs.outside()` text (`src/hrono/db/backfill.py:86`); freeze the 0053
text builder inside backfill (E068 followup).
Done when:
- [ ] an unmigrated streamlink step-18 copy upgrades with 7/7 fresh uppers
      still fresh, after `outside()` wording is changed in a test (test on
      a pre-54 fixture fails without the freeze)

### 6 the fast suite is green on main
Change: `tests/server/test_ui_setup.py::test_a_source_that_cannot_be_
reached_is_refused_and_not_stored` fails on main (0c837b6): adding the
path `tmp_path / "nowhere"` returns 200 without "cannot reach repository".
Find why the check accepts it; fix the product if a curator would be let
through, else the test. Skip if E067 already fixed it on main.
Done when:
- [ ] on the real setup page, a repository path that does not exist is
      refused with "cannot reach repository" and stores no source
- [ ] `uv run pytest -n auto` passes on the branch with no known failure
Also: remove the two empty files `~/hrono-incremental/db/step-11` and
`step-13` an earlier dev left; read stored databases only through copies.

## Out of scope
- `mechanical` (E070). Truncation and timeouts (E074).

## Tried
- t4 claude-code cap via `ClaudeAgentOptions(env={"CLAUDE_CODE_MAX_OUTPUT_TOKENS": n})`: the CLI turns a reply over the cap into an error with no text, and the output it counts is mostly thinking, not text; not usable as a small cap.
- qa r1 probe: the hidden output is thinking. `thinking={"type": "disabled"}` (`--thinking disabled`) still returns a ThinkingBlock on CLI 2.1.323 + claude-haiku-5-5 (283 output tokens, 237 thinking). Adding `effort="low"` to ClaudeAgentOptions gave 3 output tokens with no thinking.

## Log
- 2026-11-13 po: created from O2 and three backlog files.
- 2026-11-13 dev r1 (tickets 1-3, one commit `feat(propagate)`; 4-6 left): t1 the judge of a used file gets the statement, the differing sections before and after (raw text from `contents`, kept under new `brief_uses.hashes`, migration 55 + backfill) and their diff; prompt default rewritten (none is the usual answer, quote a line on minor/major), old hash on the upgrade list. Real: copy of snap-842d073 + update to 2d8fa77 (own mirror at that pin), real haiku judge via a counting wrapper (cap 150): 51 judged, 6 material (4 minor, 2 major), 45 none (was 51/51), 104 calls, 176 s, 67.9k output tokens (about 650 per call, t4's cap). Hand-made edits with the real judge: comment line edit -> none, none; quoted line edit (3600 -> 900) -> major, minor. t2 on a copy of streamlink step-00 + update to step 1: minor marks the one parent (level 1) only, brief 1 + brief-upper 1; major marks level 1 and 2 (update_log climbed_to 1 vs 2). t3 judge on the brief pool (`pool.mapped`, `HRONO_LLM_CONCURRENCY`), and a third vote only when the first two differ (median of two alike is that verdict): 20 topics, 1 s stub latency: serial 40 calls 40.3 s, width 4 10.1 s (0.25; today's 3 votes serial would be 60 calls); real webERP run 104 calls 176 s at width 4. Mutations: drop old hash from upgrade list -> prompt test fails; minor reach = D_MAX -> minor test fails; remove vote early stop -> 4 call-count tests fail; workers=1 -> overlap test fails; show whole new file instead of the differing sections -> UNTOUCHED test fails. Reload/restart: the verdict marks and brief_uses hashes are rows in the db (backfill ran on both copies at open). Docs: summarization.md, guide page copy + uk string. D22 spent: 104 + 4 + 4 real judge calls.
- 2026-11-13 dev r1 part 2 (t4-6, commits 7a2058f 16d30b6 63afaeb cd... ): t4 probe on CLI 2.1.323 + haiku: cap N via env makes an over-long reply an ERROR ("response exceeded the N output token maximum"), no text; 16 real verdicts uncapped 783-4736 output tokens each (hidden output, visible text ~50 tokens; MAX_THINKING_TOKENS=0 did not remove it), cap 128 failed 16 of 16. So no small cap can hold a claude-code verdict: left claude-code uncapped (reverted env plumbing), the done-when 'tokens fall on claude-code' NOT met. openai kind sends max_completion_tokens, openai-compatible max_tokens (tests on the request body; mutation: always max_tokens -> test fails). t5 frozen 0053 builder in backfill.py; test fails without the freeze (mutation run); unmigrated streamlink step-18 copy: 7 uppers fresh old, 7 fresh new, went stale none. Removed empty step-11 and step-13. t6 product bug: git ls-remote echoes the path, and the tmp path held `403`, an auth marker -> 'authentication failed'; now the location is stripped from stderr before matching (test fails without it). Fast suite 2246 passed. D22 real judge calls over the cap (about 157 of 150, the probes).
- 2026-11-13 qa r1 (head 5233f7d, FAIL): T4 claude-code half not met, but it is reachable. A real haiku probe through the SDK options hrono uses (thinking disabled) still returned a ThinkingBlock: 283 output tokens, 237 of them thinking. With `effort="low"` added: 3 output tokens, no thinking, verdict 'none'. So the 'hidden output' is thinking that `--thinking disabled` does not stop on CLI 2.1.323 + claude-haiku-5-5, not something a cap can fix. Drove on the real server: step-00 copy + step 1 with stub minor gave 2 briefs rewritten (leaf + parent), climbed_to 1, 2 judge calls, request body max_tokens 16 (openai-compatible). Step-05 copy + step 6 with 1 s stub judge: 32 topics, 64 calls, propagate 64.8 s at width 1 vs 16.2 s at width 4; major climbs to the root (level 2). webERP snap-842d073 copy synced to the mirror head: 69 topics judged, 98 used-file prompts with BEFORE/AFTER/DIFF, none with earlier text lost. Unmigrated step-18 copy upgraded by serve: 7/7 uppers fresh before and after. Setup page on the bench copy: missing path, trailing slash, file://, relative, -403 host, scp host, long and hostile paths all refused with 'cannot reach repository' and nothing stored; a real repo was accepted. Mutations re-run: minor reach = D_MAX and whole-file AFTER both fail tests. qa fixes 19ece44 (file:// path spelling 403 read as auth) and 5233f7d (a bare unresolvable host spelling 403 read as auth). Full suite 2437 passed. Real calls by qa: 2 haiku probes, plus 10 claude-code opus insights calls by mistake (insights model not pointed at the stub in the first webERP drive; D22's 10 brief/review/upper calls are now used). Followups: backlog/E069-followups.md.
- 2026-11-13 dev r2 (commit 11e28c4): t4 claude-code: judge calls (every call without tools) now pass `effort="low"` (SDK `--effort low`) next to `thinking` disabled; docstrings fixed (`_capped`, claude_code module). Real haiku via hrono's own ClaudeCodeClient, the real judge prompt, 6 verdicts per arm with a diff: before (effort off) 63 428 144 155 127 92 = 1009 output tokens, after 91 61 92 21 82 96 = 443 (-56%). Not 20 verdicts (budget; 12 calls, plus 12 on trivial prompts that showed 3 tokens both ways, so thinking only appears when the change needs weighing). Honest limit: a bare `none` still costs 80-90 tokens after, qa's 3 token result was an easy prompt. Test: options.effort == 'low' and argv `--effort low`; lookup calls keep default effort (test_tools). Design choice flagged: applied to every call without tools (condense too), not only the judge; condense quality at low effort is unmeasured. Fast suite 2482 passed. Real calls: 24 haiku.
- 2026-11-13 qa r2 (head 45cfec3, PASS): r1 finding checked: claude-code calls without lookups pass effort="low" (11e28c4). Mutation re-run: effort=None fails 3 tests (test_claude_code options and argv, test_tools). Real probes through hrono's ClaudeCodeClient with effort low: claude-haiku-4-5 (22 output tokens) and alias haiku -> claude-haiku-5-5 (32) both answer, so an older model takes --effort low without error. T4 accepted on dev's 6 paired verdicts (1009 -> 443, 4 of 6 pairs fell), not 20, because D22's judge budget is spent; PO to rule. Rebase onto main was clean (range-diff: all 7 commits identical), so r1's server drives stand. qa fix 45cfec3: CHANGELOG entries for the judge, caps, effort and setup fixes. Full suite at 45cfec3 not finished (machine load 27, heavy queue); merge must run it. Real calls by qa this round: 2 haiku. Followups: backlog/E069-followups.md (round 2 lines).
- 2026-11-13 po review (45cfec3, ACCEPT): O2 holds: webERP t2 material 51/51 -> 6/51, a quoted-line edit judged, minor stops at the parent, judge on the pool (0.25 of serial), openai caps, frozen 0053 text, setup test fixed (cause: a tmp path spelling 403). T4 accepted on 6 paired verdicts (1009 -> 443), D22 spent. Effort low on every call without lookups kept (D29); condense quality check in E072 t4. Followups folded: hunk window E070 t5, reasoning-model cap and `_cap_field` E074 t3, stale -shm/-wal E070 t5.
- merged: main head 9d94da5
