---
id: E075
title: a stored tree's first sync costs what Home said, and the streamlink numbers measure the right steps
priority: high
kinds: [backend, ui]
depends_on: [E073]
outcomes: [O2, O4]
journeys: [J4, J7]
waits_on: []
---

## Goal
A curator who upgrades hrono and opens Home on a stored tree must learn
what the next sync will cost before it runs. On a copy of webERP
`snap-842d073` today Home shows no notice and Health says every brief
holds, yet the first sync with no file changed makes 63 model calls
(judge 22, brief 25, upper 11, insights 5; 10 sections migrated), about
$15-20 unannounced. Two quality bars miss: a quiet sync makes zero calls,
and an upgrade's first-sync cost is announced. Separately, the published
streamlink step 6 and 16 figures (README, E070/E072) were measured on
syncs to step 18's commit, so they say the mechanical gate barely helps
when it clears 25 of 32 topics on step 6 (acceptance pass 1, D39).

## Build on
- The upgrade notice and its pricing: `health/upgrade.py` `plan`,
  `_migrating`, `moving_sections`, `_priced` (E064, E073 t2). Add the
  sections repair's section pass would migrate, decided from the stored
  rates and vectors without a model call, and the judge, brief, upper and
  insights calls their two topics then cost, priced as the rest.
- The section pass itself: `cluster/repair.py` (E072 repeats it up to five
  times); reuse its decision code as a dry run, never a copy of its rules.
- Health's brief line (`health/`), Home's notice (`_parts.html`).
- Harness fix: `dev/evidence/acceptance-1/replays/replay_fixed.py` (points
  the copy's source at the pin copy with `hrono sources set` instead of a
  `GIT_CONFIG_GLOBAL` insteadOf that hrono's git env allowlist drops, by
  design, `registry/validation/git_auth.py`). Rejected: letting
  `GIT_CONFIG_GLOBAL` through (it reopens what 017 closed).
- Acceptance's measurements: `dev/evidence/acceptance-1/replays/`,
  `rr-6.txt`, `rr-16.txt`, `weberp-repeat.json`.

## Design
- Home notice on a tree that owes moves: the existing "The next sync
  rewrites part of this tree" card, with one more clause, en and uk, e.g.
  "10 sections move to a topic that fits them better"; calls and price as
  today. No wrap at 390.
- Health: the brief line no longer says every brief holds while moves are
  owed: "Every topic has a brief that holds; the next sync moves 10
  sections" (uk the same).

## Tickets

### 1 the streamlink replay syncs to the step's own commit
Change: `docs/evaluations/2026-11-incremental/scripts/replay.py` sets the
copy's source URL to the pin copy; it checks after the sync that
`source_state` holds the step's commit and fails loudly otherwise.
Done when:
- [ ] replaying step 1, 6 and 7 on copies leaves `source_state` at each
      step's commit (printed by the harness); step 1 condenses only its
      changed sections, not 230

### 2 the README and data say what steps 6 and 16 cost
Done when:
- [ ] with the real haiku judge (at most 150 judge calls, D22), step 6 on
      step 5 and step 16 on step 15 recorded in "Steps 6 and 16 with the
      mechanical gate (E070)" and `data/replay-real/` (topics changed,
      mechanical, verdicts, judge calls and cost, leaf + upper briefs,
      against the original run); about 32 / 25 / 14 calls / 4 + 4 on
      step 6 as acceptance measured, or the reason they differ
- [ ] the E072 note under it, the "6 + 2 gate verdicts, for a hand check"
      list and "What this means" rewritten from the new replays; no figure
      from the step-18 syncs is left (grep `step6-on.json`, "6 of 48")

### 3 an upgrade's owed section moves are announced
Done when:
- [ ] on a served copy of webERP `snap-842d073` (fake text models, real
      embedder), Home shows the notice with the moves and a call count
      and price range that contains the first sync's real 63 calls; Health
      names the owed moves; en and uk, 390 and 1440, light and dark
- [ ] after that first sync, Home shows no notice and syncs 2 and 3 make 0
      calls (`harness/sync_replay.py --syncs 3`)
- [ ] the flask copy's notice is unchanged ("about 21 model calls,
      $1.32"); a freshly built tree shows no notice (test)
- [ ] if dev finds the owed moves come from the E071 placement rule alone
      (O3: a tree built before it gets no moves from the rule alone), that
      is fixed instead and the Log says which it was

## Out of scope
- Suppressing repair on a quiet sync (the moves are real misfits, D39).
- The prune basis flip and repair's re-measure cost (`backlog/E072-followups.md`).

## Tried

## Log
- 2026-11-14 po: created from acceptance pass 1 gaps 1 and 2 (D38, D39).
- 2026-11-14 dev r1: t1 596f360 replay.py points source at pin copy + check_commit; drove steps 1, 6, 7 (fake judge): source_state at each commit, step 1 condenses 1 section not 230; mutation: check_commit against step 18 fails loudly.
- 2026-11-14 dev r1: t2 2aad681 real haiku judge, step 6 on 5 (14 judge calls $0.007) and 16 on 15 (72 calls $0.039), 86 of 150; step 6: 32 topics, 25 mechanical, 7 judged, 4+4 briefs as acceptance; README section, hand-check list (25+3) and data/replay-real rewritten, replay-dry removed.
- 2026-11-14 dev r1: t3 378d540 + bdb0673. Owed moves come from stored-tree misfits nobody measured (no misfit rows, no baseline), not the E071 rule: announced, not suppressed (D39). repair.owed_moves runs the sync's section pass on temp copies of nodes/node_members/misfit; monitor misfit check now one numpy product (was ~1 min on webERP, now ~5 s first view, cached per tree state). Real app: served copy of snap-842d073: Home + Health en/uk, 390/1280, light/dark ui-check 0 problems (dev/evidence/E075/ui), restart shows same. sync_replay --syncs 3: announced 10 sections, 22-81 calls, $0.01-$15.97; real first sync 63 calls (22,25,11,5); syncs 2,3 zero calls, no notice. Flask copy plan identical to main (21 calls; $1.26 on this copy, not $1.32). Mutations: no measure refresh, no scratch tables, Health line off, cache key off, judge panel term off: each fails a test.
- 2026-11-14 qa r1: pass at cef92a3. Drove: served snap-842d073 copy, Home + Health en/uk show 10 sections, 22-81 calls, <$0.01-$15.97 and the Health line; ui-check Home + Health en/uk 1280/390 light/dark 0 problems (dev/evidence/E075/qa); sync_replay --syncs 3: 63 calls (22,25,11,5), syncs 2-3 zero calls, synced copy served shows no notice; flask plan identical to main (6 calls $0.43 on today's bench copy); streamlink replay.py steps 1 and 7 (fake judge) land on their commits, step 1 one condense call; README/data rechecked. Re-ran dev mutation (no measure refresh in owed_moves): 6 tests fail. Fixed cef92a3: Home's dry pass opened BEGIN IMMEDIATE on the main db (isolation IMMEDIATE), holding the write lock ~5 s per view and failing 'database is busy' while a sync wrote; copies now written in autocommit, test_owed_moves_never_take_the_write_lock. Full suite 2670 passed. Followups: dev/backlog/E075-followups.md.
- 2026-11-14 po: review: accepted at cef92a3. Home and Health on the webERP copy announce the 10 owed moves with a range holding the real 63 calls, en/uk 390 (qa screenshots); syncs 2-3 make 0 calls; streamlink figures from the right commits. qa followups (Home 6-13 s first view, insights missing from the plan, link, README figure) go to E077 (D42).
- merged at c128105
