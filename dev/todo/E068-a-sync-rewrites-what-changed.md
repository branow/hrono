---
id: E068
title: a sync rewrites every brief whose topic changed, and no other
priority: high
kinds: [backend]
depends_on: []
outcomes: [O1, O7]
journeys: [J4, J7]
waits_on: []
---

## Goal
A curator syncing a tree after a commit gets exactly the briefs that went
stale rewritten. Today a changed leaf can escape both judge and re-brief
(streamlink steps 7, 12, 14: the brief keeps describing old code, silently),
every upper brief beside a re-briefed lookup leaf is rewritten without a
judge because its signature hashes model text (webERP t2: 65 briefs, $35.35,
59% of a build), and a talk-back brief is rewritten on every sync forever
($0.13 floor on no-change syncs). These void every cost number O2-O4
measure (D23), so they go first.

## Build on
- `briefs.member_signature` (`src/hrono/summarize/briefs.py:26`, `:56-58`)
  and `outside()` (`:488`): sign an upper over its relations (used file path
  and that file's content hash), never over `brief_uses` text or outside
  leaves' opening lines.
- The settle rule for `COPIES`/`ECHOES` in `_rewritable` (`briefs.py:98-115`)
  and its condense twin (768c87c, `tree/update.py:174`): talk-back gets the
  same one-retry-then-settle.
- The E064 upgrade path (`src/hrono/health/upgrade.py`) for re-signing stored
  rows: a stored tree must not see every upper go stale from the new
  signature formula alone.
- Backlog: `archive/sync-changed-leaf-escapes-judge.md`,
  `archive/upper-signature-hashes-model-text.md`,
  `archive/talk-back-brief-rewritten-every-sync.md`,
  `archive/E061-followups.md`, `archive/E055-followups.md`.

## Tickets

### 1 a leaf with changed members is always judged or re-briefed
Change: find why the leaf over `src/streamlink_cli/main.py` escaped
(guess to check first: `node_members` still points at old section rows, so
the signature signs old hashes); fix the cause, not the symptom.
Done when:
- [ ] on a copy of `~/hrono-incremental/db/step-06.db` synced to step 7's
      commit (fake text models, D22), that leaf is judged or re-briefed and
      its `member_signature` moves; same for steps 11->12 and 13->14
- [ ] a test with a leaf whose sections get new content hashes fails
      without the fix
Look at: docs/evaluations/2026-11-incremental/README.md:98-104

### 2 an upper brief goes stale only when a relation's file content changes
Change: sign uppers over (file, content hash) of each relation; stored
trees are re-signed on upgrade without going stale.
Done when:
- [ ] on a copy of `~/hrono-weberp/db/snap-842d073.db` synced to `2d8fa77`
      with fake models, brief-upper calls go only to uppers over a relation
      whose file changed; the count is set beside today's main on the same
      copy, in the epic Log
- [ ] a leaf re-briefed with a new `brief_uses` wording and a `none`
      verdict rewrites no upper (test fails without the fix)
- [ ] a stored streamlink copy opened with this code, then synced three
      times with no source change, makes zero model calls

### 3 a talk-back brief is retried once per change, then settled and listed
Change: settle a talk-back like `ECHOES` after one failed retry; a member,
prompt or model change retries it once again. Fold E055: the copy check
falls back to character n-grams on text with few word runs (Japanese,
Chinese), and a copy stored before the rule is listed on Health.
Done when:
- [ ] leaf 13 of a streamlink copy is rewritten at most once over three
      no-change syncs, and Health still lists it as talk-back
- [ ] a Japanese brief copying its child is caught (test); a copy stored
      before the rule shows on Health and `unusable-briefs` (test)

### 4 an unscoped embed skips other models' condensations (E061)
Change: filter condensation bodies of other models out of the unscoped
path too (`src/hrono/embed/op.py:131`, `_allowed`).
Done when:
- [ ] a tree with an orphan body of a former condense model embeds no
      vector for it (test fails without the fix)

## Out of scope
- The judge's input and verdicts (E069, E070).

## Tried

## Log
- 2026-11-13 po: created from O1, O7 and five backlog files.
