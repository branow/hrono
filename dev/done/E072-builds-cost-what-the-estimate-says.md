---
id: E072
title: a build asks again only for what it never searched, and every estimate tells the truth
priority: high
kinds: [backend]
depends_on: [E070, E071]
outcomes: [O4]
journeys: [J2, J4, J10]
waits_on: []
---

## Goal
An admin decides to build, sync or upgrade on the estimate hrono prints.
Today it is 2-5x low (webERP build $32.50 vs $60.28, threads sync $15.29 vs
$80.55): it counts one call per leaf and none of the lookup turns, second
asks, judge, insights, repair re-briefs or migrations. And the second ask
itself fires for about 120 of 132 webERP leaves over lines like "found by
grep, not read" (about $19 of the build). The user chose option C
(2026-11-13): ask again only when nothing was searched.

## Build on
- `src/hrono/summarize/brief.py:166-185` and `lookup.unsearched`
  (`summarize/lookup.py:147`, `_UNSEARCHED`): keep "not searched", "not
  looked up", "no lookups" and a brief with no lookup; accept "not read",
  "not opened", "not pursued". The missing `sender:` rule stays.
- `src/hrono/onboarding/estimate.py:39-61, 172-185` and
  `health/upgrade.py:180` (`calls = leaves + upper`): count per stage from
  this tree's own ledger when it has one (as `upgrade.py` already does for
  tokens), else from the shipped ratios measured on webERP and streamlink.
  Rules after E069-E071: minor stops at the parent, mechanical is free,
  repair runs before the briefs.
- Backlog: `archive/lookup-second-ask-only-when-unsearched.md`,
  `archive/estimate-misses-lookups-and-insights.md`, the migrations line of
  `archive/E064-followups.md`.

## Tickets

### 1 a lookup brief is asked again only when it never searched
Done when:
- [ ] offline on a copy of `snap-842d073`, the count of the 132 stored
      briefs the new rule sends back is in the Log (about 120 today)
- [ ] tests for each phrase above, both sides; docs/summarization.md says
      the rule

### 2 build and sync estimates count every stage
Done when:
- [ ] priced from the snapshot's own ledger (the rules that run used),
      the webERP build estimate contains $60.28 in its printed range and
      the threads-source sync estimate contains $80.55 (outputs in Log)
- [ ] with no ledger, the shipped ratios give a range that contains the
      real cost of the flask bench build
- [ ] the Set up page and the CLI dry run print the same figures, with
      their basis for metered and subscription providers

### 3 the upgrade estimate counts migrations and repair re-briefs
Done when:
- [ ] on the flask bench copy the upgrade notice's call count matches the
      sync that follows (28, not 25, today), within its "about"

### 4 a condensation at low effort says what it said at default
Change: E069 made every claude-code call without lookups run at
`effort="low"` (D29), condense included. Check it costs no brief quality;
if it does, limit low effort to the judge (`_capped` params).
Done when:
- [ ] three flask bench leaves condensed with real claude-code at default
      and at low effort (6 calls, D22): output tokens and both texts in
      `evidence/E072/`
- [ ] human: the three pairs say the same thing

### 5 a sync over an unchanged webERP copy calls nothing
Change: backlog `archive/sync-never-quiet-on-weberp-copy.md`. `update`
reports `sql/demo.sql`, `sql/mysql/upgrade2.9-2.9a.sql` and
`companies/weberpdemo/reportwriter/labels.xml` changed on every sync.
Find why `diff.diff` returns them (line endings, size, a filter) and fix
it; skip what E071 already fixed.
Done when:
- [ ] a copy of `snap-842d073` synced at its own commit three times, fake
      models: the second and third syncs report no changed file and make
      0 model calls (Log); if attached-by-proximity reviews still move
      children, the count and why are in the Log
- [ ] E071 qa followups: `repair` with an unknown `scope.part` (e.g.
      `topic`) is refused with a named error, as `scope.dirty` is
      (`cluster/repair.py:87`, test); the webERP README's E071 column
      gives the final head's counts (21 parents, 118 judge calls), not
      round 1's (`docs/evaluations/2026-11-weberp/README.md:878`)

### 6 a `none` verdict rewrites nothing
Change (D32): a leaf the judge settles as `none` adopts its new member
set, as `mechanical` does; its brief stays. `minor` and `major` still
re-brief the leaf. Backlog `archive/none-verdict-still-rewrites-the-leaf.md`.
Done when:
- [ ] the step 6 replay on a copy of `~/hrono-incremental/db/step-05.db`
      with a fake judge that says `none` makes 0 leaf brief calls for the
      `none` topics (42 today), and `minor` topics are still re-briefed
      (test fails without the fix; counts in the Log)
- [ ] the estimates of t2 and t3 price `none` as free
- [ ] docs/summarization.md says `none` keeps the brief and records the
      member set
- [ ] E074 followup: a sync whose brief stage left a timed-out topic does
      not brief it again in adopt (`tree/sync_chain.py:211`): on the flask
      copy with a stub claude that hangs on one topic only, the sync takes
      one 300 s timeout, not two, briefs the other topics, and keeps that
      run's `topics_left` (test with the one-marker stub replaces the
      all-hang stub in `tests/summarize/test_brief_timeout.py:25`)
- [ ] E070 followup: removing `from typing import TYPE_CHECKING` while an
      `if TYPE_CHECKING:` block stays is judged, not `mechanical`: the names
      an `if` test reads must still be bound (`summarize/mechanical.py:183`,
      test that fails on 702de1a's gate)

## Out of scope
- Live price lookups; per-provider price tables beyond today's.

## Tried

## Log
- 2026-11-13 po: created from O4 and two backlog files.
- 2026-11-13 po: t4 (condense at low effort, D29) and t5 (quiet webERP sync) added from E069 followups and E071 dev's finding.
- 2026-11-13 po: t5 gains E071's round-2 qa followups; t6 (`none` keeps the brief, D32) from E070 dev's finding.
- 2026-11-14 po: t6 gains E074's adopt re-brief followup (D35).
- 2026-11-14 po: t6 gains E070's TYPE_CHECKING gate followup (D36).
- 2026-11-14 dev r1: started; tickets 1-3 this call.
- 2026-11-14 dev r1 t1 (056c178): `_UNSEARCHED` keeps "not searched", "not looked up", "no lookups/searches"; "not read/opened/pursued" accepted. Offline on a backup of `snap-842d073`: of the 132 stored briefs (after their second ask) the old rule sends back 97, the new rule 54 (74 lines, all "not searched"/"not looked up"; none left over "not read"); the webERP build's first-ask figure (about 120 of 132) is in the backlog note, the ledger shows 252 brief calls for 132 leaves. Test: both sides of every phrase (parametrized) drive `lookup.unsearched`; mutation: add `read` back to the regex, `listed by grep, not read` case fails. docs/summarization.md says the rule.
- 2026-11-14 dev r1 t2 (9995df7): `onboarding/rates.py` (Shape/Rate: calls per unit and tokens per call, `measured` from a tree's own ledger, shipped shapes baked from requests+streamlink and webERP) and `estimate.py` (every stage: condense packs, brief with second asks, brief-upper by measured uppers per leaf, insights when on, judge in a sync's high end; money is a range: own ledger +-20%, shipped = the two shapes +-10%). Real data via tests (slow, skipped if the run is not kept): webERP build from its own ledger 60.27 in (48.2, 72.3) and from shipped lookups ratios (44.9, 66.3); threads sync of 974 sections priced on the 842d073 ledger (23.5, 85.6) holds 80.55; flask (held out of the two shipped trees) real 2.41 in (2.0, 2.8) from shipped, (1.9, 2.9) from its own ledger. `GET /trees/{name}/estimate[?sections=N]` + `hrono tree estimate <tree> [--sections N]` + the Set up page read one function (`for_tree`/`sync`); driven on a served copy of the bench (flask built: 400 without sections, 40 sections gives 26 calls, $0.40-$1.50 via CLI; unknown tree 404). Finding: jobs are swept after 30 days, so a ledger loses its tree; `measured` falls back to the whole ledger only when the install has one tree (test). Mutations: ledger ignored (4 tests fail), no judge in sync (2), lookups ignored (2). uk strings for the 3 basis lines added.
- 2026-11-14 dev r1 t3 (69d98ce): the upgrade notice counts topics repair will migrate (`repair.needs_migrate`, now public, 2 to 30 members, not already counted; only when the baseline is kept, i.e. no moving sections). Flask bench copy (served copy: prompts seeded, 19 older, 287 moving): notice 21 calls; fake-model sync of a copy (script `.hrono/e072/bench_sync.py`, local): brief 18 + brief-upper 3 = 21 (the fake's upper answers fail the quality gate and are asked twice, 6 raw calls); the "28 vs 25" of E064 no longer shows because the bench copy has 0 migrations today, so the migration count is proven by the 3 tests (mutation: remove the call, test fails).
- 2026-11-14 dev r1 part 2: t4-t6 built.
- t4 (1f7fece): three flask sections (1.4, 2.9, 7.0 KB) condensed with real claude-code haiku at default effort and at `low` (6 calls); output tokens default vs low 1516/630, 2513/1820, 2957/2597; texts and `effort.py` in `dev/evidence/E072/` (local). The pairs state the same facts (parameters, rules, ABSENT lines); low is shorter, none lost a fact I could find. human: confirm the three pairs say the same; low effort stays for every stage. No code change, a measured note in the `claude_code.py` docstring.
- t5 (2069730): cause found: a split leaves out an `encoded` section (runs of 400+ bytes with no whitespace), so the stored sections never tile `sql/demo.sql` (386181 of 644543 bytes) or `upgrade2.9-2.9a.sql`, and `labels.xml` has 0 sections, so `diff.diff` hashed them as changed/new each sync. Fix: `diff` compares what a split keeps (`_same_kept`, only for files holding a long run). Replay (`sync_replay.py --syncs 6`, now moves the mirror's branch so a repeat sync fetches the same commit; before, the 2nd sync pulled the original tip) on `snap-842d073`: files changed 0 on all six. Model calls: sync 1 22 judge/25 brief/11 upper/5 insights (10 sections migrated), sync 2 4/4/3/2 (3 migrated), sync 3 4/4/3/2 (2 migrated), syncs 4-6 none. So the 2nd and 3rd syncs are NOT call-free: repair migrates sections in waves (10, 3, 2), not attached-by-proximity moves; backlog `repeat-sync-migrates-in-waves.md`. Repair refuses an unknown `scope.part` and a bad `dirty` before any change (tests, mutation: drop the check, test fails). README E071 column now 21 parents, 157 brief calls, 118 judge calls (main 102 judge, rerun figures) and a "repeat sync" section. Mutation: `_same_kept` returns False, both new diff tests fail.
- t6 (8ca9db0): `none` adopts the new member set like `mechanical` (`propagate._record`); minor/major still rewrite. `scripts/replay.py 6 on <dir> --judge fake` (all models fake): 42 `none` + 6 `mechanical`, 0 brief calls (42 before); new `--judge fake-minor`: 42 leaf + 20 upper brief calls. Unit tests: none keeps text and adopts signature, minor leaves it owed; mutation back to `== "mechanical"` fails the none test. `test_a_re_brief_clears_the_judged_marker` and the talk-back sync test used `none` to leave a brief owed; they now use `minor` and a stale mark. Estimates: the sync high end stays the all-minor/major worst case (a `none` topic costs its judge call only, said in the basis text and docs/api.md); the upgrade notice counts older briefs (a prompt or model change rewrites them whatever the verdict) and migrating topics as an upper bound (a `none` verdict there keeps the brief); docs/summarization.md says none keeps the brief.
- t6 E074 followup (2eb6b5a): `brief(skip=, left=)`; the sync passes the topics its brief stage left to adopt, which skips them. Drive on a copy of the flask bench (`.hrono/e072/bench_hang.py`, upgrade re-briefs of 18 leaf topics, real SDK over a stub `claude` that hangs on one file path, timeout 8 s): 28 claude calls, 1 on the hung topic (not 2), 17 others briefed, brief stage keeps `topics_left` 1. Test: `Hangs` client in test_sync_chain (fails with `skip=()`); `claude_stub(hang_on=...)` one-marker stub replaces the all-hang stub in `test_brief_timeout.py`.
- t6 E070 followup (2eb6b5a): names an `if` test reads count as used, so removing `from typing import TYPE_CHECKING` (or `import typing`) while `if TYPE_CHECKING:` stays is judged; 3 cases in `test_python_gate`, 2 fail on the old gate.
- simplify (single pass, no agents): no change kept; a first-sync shortcut in `diff` broke the all-encoded test and was reverted.
- 2026-11-14 dev r1: fast suite 2423 passed, 4 skipped (43 s). Handed to qa.
- 2026-11-14 qa r1: fail at 63edd64 (qa test commit on 2eb6b5a). Drove: served bench copy, `GET /trees/{name}/estimate` + `hrono tree estimate` + Set up page (plain, lookups, insights, metered, uk; hostile sections -5/abc/0/1e11, unknown tree, no auth; ui-check 1280/390 clean), webERP `sync_replay.py --syncs 3` (0 files changed; calls 22/25/11/5, then 4/4/3/2 twice; migrated 10, 3, 2), flask upgrade notice 21 vs fake sync 18 brief + 3 upper topics, step 6 replay fake (0 briefs, 42 none) and fake-minor (42 + 20). Mutation re-run: TYPE_CHECKING if-test names removed, 2 gate cases fail. Added qa test: metered range on page = API (bites). Full suite 2629 passed. Blocking: t5 syncs 2-3 not call-free (repair waves); `rates.measured` divides the whole ledger (every sync) by the tree's size, so the own-ledger shape and sync estimate grow each sync (streamlink step-18: 4.49 briefs/leaf, 9.0 upper, 6.7 judge; range $0.29-$28.70 vs real $1.59). Followups: dev/backlog/E072-followups.md.
- 2026-11-14 dev r2: (1) 31c3bb1 repair repeats the section pass (MAX_PASSES 5), refreshing leaf misfits between passes. Drive: sync_replay.py 842d073 --syncs 4 on copies: sync 1 22/25/11/5 calls, syncs 2-4 zero calls, 0 files changed. Test: test_one_repair_finishes_the_moves_the_first_pass_leaves; mutation MAX_PASSES=1 fails it. README repeat-sync table and clustering.md updated. (2) 8ad5bce rates._ledger counts calls per unit from maintain jobs only (tokens per call from all); swept jobs give no ledger (shipped ratios). Test: test_syncs_in_the_ledger_do_not_raise_the_estimate (build + 3 syncs, same estimate; fails on old code); swept-job test now expects PLAIN. Real webERP/threads/flask ledger tests pass. Fast suite 2426 passed, 4 skipped.
- 2026-11-14 qa r2: pass at 69910f2. Both r1 blockers fixed. Drove: sync_replay.py 842d073 --syncs 3 on copies (0 files changed; sync 1 22/25/11/5 calls, 10 migrated; syncs 2-3 no call); served copy of streamlink step-17 (one build + 17 syncs), `GET /trees/streamlink/estimate?sections=15` and `hrono tree estimate streamlink --sections 15`: own ledger, 1.0 brief calls a topic (was 4.5), 63 calls, $0.15-$6.91, real step-18 cost $1.59 (0 sections: $0.07-$6.79, was $0.29-$28.70); hostile CLI inputs (-3, unknown tree, none). Mutations re-run: MAX_PASSES=1 fails test_one_repair_finishes...; built->all calls fails test_syncs_in_the_ledger... Fixed 69910f2: stale replay-harness docstring (three files 'never quiet'), repair docstring said 'moved topics' where every leaf is measured; qa test prices step 18 on step 17's ledger (fails on r1 code: 4.34 calls a topic). Full suite 2632 passed, 4 skipped. Followups: dev/backlog/E072-followups.md (+2).
- 2026-11-14 po: accepted at 69910f2. O4 holds: 54 of 132 briefs asked again, all over unsearched lines; webERP $60.28 and threads $80.55 inside their ranges, step 18's $1.59 inside its own-ledger range; repeat webERP syncs call nothing; `none` keeps the brief. The quiet-sync midpoint, the `--sections` hint, the Optional/Final gate and the copy go to E073 t6 (D37).
- merged at main 591162b
