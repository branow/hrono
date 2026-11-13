---
id: E070
title: a format, lint or typing change rewrites no brief
priority: high
kinds: [backend, perf]
depends_on: [E069]
outcomes: [O2]
journeys: [J4]
waits_on: []
---

## Goal
A curator whose repository gets a linter or type-checker upgrade pays
today about half a build for briefs that say the same thing (streamlink
step 6: 51.4%, step 16: 56.6%). The user ruled (2026-11-13) that such a
change is `mechanical`: it rewrites nothing, like `none`, and is logged as
its own word. Built after E068 and E069, then measured.

## Build on
- research/change-impact-judging.md. A non-model gate first: parse the
  old and new span and compare normalised trees, as Black's safety check
  does (`ast.compare`, Python 3.13, no new dependency). Normalise: drop
  type annotations and `# type:` comments, compare imports as a sorted set,
  whitespace-normalise only docstrings the brief does not quote. Other
  languages: tree-sitter (already a dependency) node types plus leaf text,
  comment nodes skipped. A parse failure, or a changed comment or docstring
  the brief quotes, goes to the judge, never to `mechanical`.
- Per span, not per commit: a leaf whose changed sections all pass the
  gate is `mechanical` with no call; otherwise the judge sees only the
  sections that differ.
- The judge itself may answer `mechanical` (new verdict word in the prompt;
  old default's hash on the upgrade list).
- The leaf's member signature moves (content changed); its brief stays.
- Rejected: difftastic, GumTree (diff output, not a verdict; rename
  tolerance is wrong here); `.git-blame-ignore-revs` as proof.

## Tickets

### 1 equal normalised syntax is `mechanical` with no call
Done when:
- [ ] tests: reformat, import reorder, added annotations -> `mechanical`;
      a renamed argument, a changed default, a docstring the brief quotes,
      unparsable text -> judged
- [ ] the verdict log says which gate decided (`ast-equal` or `judge`)

### 2 the judge can answer `mechanical`
Done when:
- [ ] `mechanical` rewrites nothing, adds no drift, and shows as its own
      word in the run's verdict counts (CLI and Runs page)
- [ ] docs/summarization.md says the verdicts and the gate

### 3 steps 6 and 16 replayed cost a small part of what they did
Change: replay on copies of `~/hrono-incremental/db/step-05.db` and
`step-15.db` with the real judge (D22) and fake brief models, twice each:
gate on, and gate off (judge alone).
Done when:
- [ ] calls, cost and verdicts of the four replays set beside 51.4% and
      56.6% of a build in docs/evaluations/2026-11-incremental/README.md
- [ ] ten `mechanical` verdicts listed with their diffs for a hand check
- [ ] human: the ten sampled `mechanical` verdicts hold against the diff

### 4 server-level sync tests use one fake model server
Change: a small fake openai-compatible server fixture (`tests/live/` or
`tests/conftest.py`) that server-level sync tests reuse, so E068's drives
(a changed leaf judged and re-briefed, three no-change syncs at 0 calls,
an unscoped embed skipping an orphan body) run in the suite on a small
generated tree, not only in a qa scratchpad (E068 followup).
Done when:
- [ ] those three drives are tests through `hrono serve` and the CLI, and
      each fails when its E068 fix is reverted

### 5 the judge sees the changed part of a long section
Change: `_used_change` (`src/hrono/summarize/propagate.py`) shows a window
around each diff hunk, not the first `_SPAN` chars of the section (E069
qa: 146 of 162 file parts on the webERP copy were cut before the hunk;
median judge prompt 36k chars).
Done when:
- [ ] on the webERP copy of t1 of E069 (snap-842d073 synced to 2d8fa77),
      every used-file part the judge gets contains its hunk; parts cut
      before the hunk and median prompt size, before and after, in the Log
- [ ] a section whose only change is past 6000 chars: the real judge sees
      that line and says minor or major when the statement quotes it
Also: remove the -shm/-wal files beside the stored step dbs in
`~/hrono-incremental/db` once no process holds them; open them only
through copies.

## Out of scope
- Rename tolerance; non-code sources (Confluence, Notion) go to the judge.

## Tried

## Log
- 2026-11-13 po: created from O2 and mechanical-change-verdict.
- 2026-11-13 po: t5 added from E069 followups (hunk window, stale -shm/-wal).
