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
- 2026-11-13 dev: round 1 started, worktree .claude/worktrees/E068, branch epic/E068.
- 2026-11-13 dev t1 (7c3410f): premise false. Stored step dbs (all 18 steps) and replays of 6->7, 11->12, 13->14 on copies with fake models (judge+brief+embed real encoder): the leaf whose section content hashes changed (33, 33, 32) is judged, re-briefed, member_signature moves; the other main.py leaf only had re-minted section ids, same hashes, owed nothing. No code fix; added test_a_leaf_whose_sections_changed_is_judged_and_re_briefed (mutation: propagate._changed_leaves drops the topic -> fails) and corrected H2b in the evaluation README.
- 2026-11-13 dev t2 (a47a4bd): upper signs (file, lookup.signature) per crossing relation; migration 54 re-signs stored uppers the old formula called fresh. webERP snap-842d073 -> 2d8fa77, fake models, judge none, brief_uses wording kept: main = 11 brief-upper calls, 5 level-1 uppers re-signed; branch = 10 calls, same 5; all 5 have a changed relation file (includes/session.php, MiscFunctions.php, SQL_CommonFunctions.php, LoginFunctions.php), root (no relation) untouched. This 5-file change touches every area, so the gain is nil here; the unit test shows it where an area has none. Streamlink step-18 copy opened (migration ran) then 3 no-change syncs: 0 model calls. Mutations: _relations hashing outside() text -> wording+file tests fail; backfill step disabled -> resign test fails; relation signature without content hash -> file test fails.
- 2026-11-13 dev t3 (a01bdb9): _rewritable settles any stored flag the gate still raises; shape.copies char n-grams under 6 runs; briefs._copy lists pre-rule copies. Streamlink step-18 copy: leaf 13 talks-to-the-caller, 3 no-change syncs -> 0 calls, still listed by unusable_in. Tests changed: test_unusable_briefs (talk-back no longer retried), settled-echo test. Mutations: _rewritable back to ECHOES-only -> sync_chain and unusable tests fail; char fallback off -> Japanese test fails; _copy removed -> pre-rule test fails.
- 2026-11-13 dev: chunk 1 done (t1-t3); t4 (E061 unscoped embed) left for the next call. Fast suite not yet run.
- 2026-11-13 dev: t4 done (62283d1, fix embed unscoped: _foreign_condensations); verified by test over an orphan body of a former condense model; mutation: disable the filter -> test fails. Fast suite: 2 failures, one mine (health copies test stored no real copy, fixed), one pre-existing on main (test_ui_setup unreachable-source, network). Simplify done. Handing to qa.
- 2026-11-13 qa: pass at 3679caf. Drove on copies through `hrono serve` + CLI, text models on a local fake openai-compatible server: step-06 synced to step 7 (df8ee64): leaf 33 judged (minor), re-briefed, member_signature moved; leaf 32's main.py sections keep the same content hashes (premise of t1 false, confirmed); step-18 copy (migration 54 ran) 3 no-change syncs = 0 model calls, leaf 13 still talks-to-the-caller, listed by GET unusable-briefs and on Health ('A sync will not rewrite it'); unscoped flask copy with an orphan old-condense body, POST /jobs embed: orphan gets no vector (1312 current condensations embedded). Migration 54 on unmigrated step-18, webERP snap-842d073 and flask: 7/7, 6/6, 9/9 fresh uppers stay fresh; the new copy rule catches no stored brief on any of them (no unannounced rewrite). Mutations re-run: relation signed without content hash -> test_a_changed_relation_file... fails; foreign filter off -> orphan test fails. Full suite: 2418 passed, 1 failed (test_ui_setup unreachable source, fails on main too: backlog/flaky-...md). No fixes. Followups: backlog/E068-followups.md.
- 2026-11-13 po: accepted at 3679caf. O1 holds on the replays (t1 premise false, regression test kept), O7's no-change sync costs 0 calls, migration 54 keeps stored uppers fresh. Followups folded: frozen 0053 formula and the setup-test failure into E069 (t5, t6), the fake openai-compatible fixture into E070 (t4).
- merged at main 3fa5d96
