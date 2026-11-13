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

## Log
- 2026-11-13 po: created from O2 and three backlog files.
