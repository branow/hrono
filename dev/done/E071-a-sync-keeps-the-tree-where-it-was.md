---
id: E071
title: a sync keeps the tree where it was, and briefs each topic once
priority: high
kinds: [backend, perf]
depends_on: [E068]
outcomes: [O3]
journeys: [J4]
waits_on: []
---

## Goal
A curator expects a sync to leave untouched topics where they were and to
pay for each brief once. Today repair splits and migrates sections after
the briefs are written, so those topics are briefed twice (webERP threads:
384 brief calls, $80.55), and a topic above the bottom level is placed by
its brief text alone, so a re-brief moves it (webERP t2: 8 parents
changed). Both are user rulings of 2026-11-13.

## Build on
- `src/hrono/tree/sync_chain.py:89-150`: run the section part of repair
  (split, migrate, dissolve) right after update, before propagate; the
  condensation embed the monitor needs moves before it; `migrate_children`
  stays after the briefs.
- `src/hrono/cluster/blend.py` (sections already blend `0.6 text + 0.4
  folders`): a topic's vector is `[sqrt(0.6) brief ; sqrt(0.4) folders]`,
  folders the renormalised mean of the `folder_vector`s of every section
  under it (user, 2026-11-13; not their common root). Used in
  `cluster-briefs`, `migrate_children`, `replace_children`, attach and the
  parent centroids (`cluster/levels.py:314`, `:412`).
- E064's baseline reset for stored trees (`health/upgrade.py`): a tree built
  before the change gets no move from the new rule alone.
- Backlog: `archive/repair-before-brief.md`,
  `archive/topics-placed-by-path-too.md`.

## Tickets

### 1 section repair runs before the briefs
Done when:
- [ ] a sync whose change splits a topic writes each new topic's brief
      once (test on the call count; fails on today's order)
- [ ] docs/architecture.md lists the new stage order

### 2 a topic is placed by its brief and its sections' folders
Done when:
- [ ] a re-brief with unchanged sections moves no topic (test fails
      without the fix)
- [ ] docs/clustering.md says the vector and its weights

### 3 a stored tree gets no move from the rule change alone
Change (PO ruling, D31): on the sync that sets `topic_space` to 1, every
edge stored as attached by proximity is recorded unforced in place (kept
as an ordinary child, not reviewed), since the old rule placed it. Edges
attached after the switch are reviewed every sync, as settled.
Done when:
- [ ] a copy of `snap-842d073` (synced once on main, the 3 re-diffing
      files excluded; E072 t5 fixes them) synced 3 times over HTTP with
      no source change moves no topic and makes zero calls on every sync
- [ ] an edge attached after the switch is still reviewed and moves when
      it misfits (test fails if attached review is dropped)

### 5 round-1 followups
Done when:
- [ ] migration renamed `0056_topic_space.sql` after a rebase on main;
      every database opens and tests/db/test_migrations.py passes
- [ ] `scope.dirty` with a non-number is refused with a named error
- [ ] docs/api.md lists `repair`'s `scope.part` and `scope.dirty`
- [ ] health/upgrade.py counts an upper topic once (the union)
- [ ] the webERP README says why judge calls rose 153 -> 177
- [ ] the harness files pass ruff

### 4 webERP t2 changes fewer parents
Done when:
- [ ] a copy of `snap-842d073` synced to `2d8fa77` with fake text models
      changes fewer parents than today's main on the same copy with the
      same models; both counts and brief calls in the Log and in
      docs/evaluations/2026-11-weberp/README.md

## Out of scope
- Re-clustering stored trees; the bcreg rebuild (Q3).

## Tried
- round 1: in a sync only rewritten topics may change parent, attached-by-proximity edges always reviewed: on a stored webERP copy (no source change, 3 re-diffing files excluded) the first sync still moves 2 attached edges (55, 118) by the new rule alone (main's next sync leaves them) and pays 3 brief-upper + 2 insights calls; syncs 2-3 are quiet.

## Log
- 2026-11-13 po: created from O3 and two backlog files.
- 2026-11-13 dev: round 1 started, worktree .claude/worktrees/E071
- 2026-11-13 dev t1 0a26cff: repair split in two (`scope.part` sections|topics); chain is update, embed, monitor, repair sections, propagate, brief, brief-upper, embed, repair topics, adopt, embed. Test `test_a_topic_a_sync_splits_is_briefed_once` (leaf brief calls == leaves standing). Mutation: sections repair moved back after the briefs -> test fails. Real app: replayed webERP syncs on copies of snap-842d073 (harness/sync_replay.py, real embedder, fake text models; `hrono serve` has no fake provider, so not driven over HTTP). Also fixed health/upgrade.py plan: a topic that splits is no longer counted as briefed itself.
- 2026-11-13 dev t2 000a25f: topic vector `[sqrt(.6) brief ; sqrt(.4) folders]`, folders = renormalised mean of the sections' folder_vectors (one recursive query per level, sparse sums); used by cluster-briefs, attach, migrate_children, replace_children, upper_misfits and parent centroids (`levels.level_vectors`). Tests: re-brief at 50 degrees moves nothing; files moving too does move it; vector equals clustering_vector(brief, mean folders). Mutation: folders dropped -> the re-brief and vector tests fail.
- 2026-11-13 dev t3 bcc4be2: migration 0055 `tree_batch.topic_space` (existing rows 0, new rows 1); first sync of a flagged-0 tree drops the baseline, measures afresh, sets 1. In a sync only topics whose brief the run rewrote (or attached by proximity) may change parent (`repair scope.dirty`, `changes.rewritten`). Mutations: dirty filter removed -> "untouched stays" test fails; stored flag ignored -> baseline test fails.
- 2026-11-13 dev t3 FINDING: the literal Done when (snap-842d073 synced at its own commit moves no topic, zero calls) is not measurable: main itself, same copy, fake models, second sync: 3 files re-diffed every sync (changed=true), 3 sections migrate, 7-10 children change parent, 4 brief + 5 upper calls (backlog/sync-never-quiet-on-weberp-copy.md). Measured on a copy synced once on main (stored old-rule tree, 3 files excluded so update is quiet): main 10 parents changed, 3 migrated, 9 briefs; this branch 5 parents changed (all attached-by-proximity edges, by design always reviewed), 0 migrated, 3 upper briefs. Rule change alone: `repair topics` on the stored tree with the new rule alone would move 16 of 132 level-1 children; with the filter it moves 0 (test + replay).
- 2026-11-13 dev t4 1563ea1: replay of snap-842d073 synced to 2d8fa77, real embedder, fake text models, one sync each (harness/sync_replay.py; main via PYTHONPATH to a main checkout). Main e488e35: 78 parents changed, 10 migrated, 152+15 briefs, 153 judge calls. Branch: 31 parents changed, 10 migrated, 145+14 briefs, 177 judge calls (cause not investigated). Counts in docs/evaluations/2026-11-weberp/README.md.
- 2026-11-13 dev handoff: fast suite 2279 pass, 1 fail (tests/server/test_ui_setup.py unreachable-source test, fails on main too; backlog/ui-setup-unreachable-source-test-fails-on-main.md). Fixed a shadowed `_repair_job` helper in tests/cluster/test_levels.py (fix: commit). simplify: single inline pass, nothing to change.
- 2026-11-13 qa round 1 FAIL head 3058a97: drove 3 syncs over HTTP (hrono serve + CLI, fake OpenAI-compatible server, harness/http_drive.sh) on a stored webERP copy with a restart: sync 1 moves 2 attached edges and makes 5 calls, then 0 and 0; flag and baseline survive the restart; unknown tree refused, double sync dedups. T4 replay reproduced (main 78 parents vs branch 31). Mutations: dirty filter in repair (bites); dirty list in sync (did not bite, fixed 2a10bd2); upgrade plan split line (did not bite, fixed 05951dc). Full suite green but for the setup test main fixed in 88afc1a. Blocking: T3 not met (PO ruling asked, ticket_defect), migration 0055 clashes with main's 0055_brief_uses_hashes.sql. Followups: dev/backlog/E071-followups.md.
- 2026-11-13 po: ruled on qa round 1 (D31): T3 holds stored attached edges as unforced on the switch sync, not option (i) or (ii); the 3-file re-diff stays in E072 t5; T5 adds the migration rename and qa's followups.
- 2026-11-13 dev round 2: rebased on main; migration renamed 0056_topic_space.sql, test_migrations has 56 (commit "fix(db)..."). T3: `enter_topic_space` records every stored attached edge unforced in place; edges attached later stay reviewed. Real app: copy of snap-842d073 synced once on main (sync_replay, 3 files excluded, schema 55), then harness/http_drive.sh on this branch: syncs 1, restart, 2, 3 each "changed False", moved none, 0 calls; topic_space 0 -> 1 after sync 1, baseline kept over the restart. Tests: stored attached edge stays and is unforced; edge attached after the switch moves when it misfits. Mutations: unforce UPDATE turned into a no-op -> unforce test fails; union -> len(above) -> upper test fails.
- 2026-11-13 dev round 2 T5: scope.dirty non-list/non-number refused with ClusterError "scope.dirty must be a list of topic ids (numbers)" (test); docs/api.md lists scope.part and scope.dirty; upgrade plan counts the union (test, 7 calls not 8); webERP README says why judge calls rose: replay on current main 51 topics judged / 102 calls vs branch 59 / 118 (section repair now before propagate, so the 10 migrated sections' leaves are judged); sync_replay.py ruff-clean and prints topics_judged; docs/clustering.md describes the unforce step. Fast suite 2301 pass, 4 skipped. simplify: nothing to change.
- 2026-11-13 qa round 2 PASS head 7143df0: drove harness/http_drive.sh on my own copy of snap-842d073 synced once on main ceb078a (3 files excluded): syncs 1, restart, 2, 3 all changed False, 0 calls, all 135 edges as stored, 30 stored attached edges unforced, topic_space 0->1, baseline kept over restart. Hostile repair scopes over POST /jobs: dirty ["x"], "12", [true], [1.5] fail with the named cluster-error; unknown tree 404; 200000 ids succeed. Mutations: attached review dropped from repair -> after-switch test fails (bites); unforce on every sync -> suite green (fixed ff2f350: sync-level test, bites both ways). Fixed c2876b2: a tree built and never synced (no tree_batch row: snap-842d073, the bench trees) read as on the topic rule, so its first sync reviewed stored attached edges by the new rule; migration 0056 now marks it stored (test). T4 rerun at head: 21 parents changed (main 78), 145+12 briefs, 118 judge calls; README updated (7143df0). ui-check Home and Health 1280/390 clean. Full suite 2497 passed. Followups: dev/backlog/E071-followups.md.
- 2026-11-13 po: accepted at 7143df0. A stored webERP copy synced 3 times over HTTP with a restart moves nothing and calls nothing; t2 changes 21 parents against main's 78; a never-synced tree is marked stored. The two open qa followups (unknown scope.part, README table header) go to E072 t5.
- merged: main at 15f8676
