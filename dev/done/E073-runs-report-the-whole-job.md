---
id: E073
title: Runs and Home report the whole job, quickly, in words that read right
priority: high
kinds: [ui, backend, perf]
depends_on: [E072]
outcomes: [O4, O7]
journeys: [J7, J10]
waits_on: []
---

## Goal
A curator reads on Runs and in the CLI what a sync did and cost. A job
reclaimed after a restart reports only its last part (webERP t2: "judged
3, briefed 51" over 162 judge and 118 brief calls in the ledger). Home
computes its rewrite plan with one query per condensation (0.55 s on
bcreg). And qa left small copy faults on these pages (E064, E066).

## Build on
- The ledger rows per job (`usage/`) are the truth; the job result sums
  every run of the job, or says it covers the part after the restart.
  `jobs/store.py:125` `reclaim`, `jobs/worker.py:89`.
- `health/upgrade.py:115` `_moving`: one join instead of a query per
  condensation.
- Money: route every shown cost through `setup.dollars` (cents, "<$0.01");
  grep every other place that shows money (project lesson, E066).
- Backlog: `archive/reclaimed-job-result-counts-last-run.md`,
  `archive/E064-followups.md`, `archive/E066-followups.md`.

## Design
- Run result after a reclaim: the same counts line as today, summed over
  the whole job; if it cannot be summed, a second line "Counts since the
  restart at <time>". uk the same.
- Moving line on Home (`_parts.html:125`): one short clause, en and uk,
  e.g. "N sections move to their condensation's topic"; no wrap at 390.
- An idle settle's title: "settle - nothing to place or review".
- A failed review in uk names its item once, in Ukrainian, with no
  repeated stage word.

## Tickets

### 1 a reclaimed job reports the whole job's work
Done when:
- [ ] a flask-copy sync killed mid-run and reclaimed (fake models) shows
      counts on Runs and in `hrono jobs show` equal to its ledger rows
- [ ] E074 followup: a sync's own outcome sums its stages' `left` and
      `topics_left` (`tree/sync_chain.py:318`), so the run page summary and
      the first CLI line of a sync whose brief stage left a topic say
      "1 topic left for the next run" (test)

### 2 Home's rewrite plan is one query
Done when:
- [ ] Home load time on the largest stored tree, before and after, in the
      Log (0.55 s today on bcreg); the plan is unchanged (test)

### 3 the E064 copy and test
Done when:
- [ ] the moving line fits one line at 390 in en and uk, light and dark
- [ ] `test_a_baseline_taken_on_raw_vectors_is_measured_again_after_an_upgrade`
      fixture has a real misfit, so `settle_due` fails without the reset

### 4 the E066 copy items
Done when:
- [ ] a finding with an odd number of backticks renders every pair as code
      and the stray one as text (test)
- [ ] a failed review in uk names its item in Ukrainian once (test, and
      the uk Runs page at 390)
- [ ] a run's Spent card shows cents or "<$0.01", never "$0.0000"
- [ ] an idle settle says it found nothing to do
- [ ] the uk run page's health and monitor stage lines read "stale" and
      "measured" in Ukrainian (COUNTED entries, `server/outcome.py:170`)
- [ ] E070 followup: the run page at 390 does not scroll sideways (498 px
      today): the Stage table's cost note wraps under its value and the
      Changes diff lines scroll inside their own box; en and uk, light and
      dark, on the stored step 6 replay

### 5 the E067 followups: refusals in the reader's language, rename after validation
Change: `archive/E067-followups.md`.
Done when:
- [ ] on the uk dashboard, a refused source delete names its trees in
      Ukrainian with links to each tree's settings (no CLI command), and the
      rename refusals (name taken, not a name, a job is running) are
      Ukrainian field errors; the uk page at 390
- [ ] a tree edit with a new name and no source ticked is refused whole:
      the name is unchanged (test)
- [ ] `hrono tree config rename` names the profile's `default_tree` when it
      holds the old name
- [ ] after `sources rm`, condensation-text and path vectors no remaining
      section uses are gone, and other sources' vectors stay (counts on the
      streamlink step-18 copy, test)
Look at: src/hrono/server/ui/settings.py:251,870,
src/hrono/registry/collections/sources.py:546, registry/collections/trees.py:225

### 6 the E072 followups: a sync estimate says the likely cost; the gate keeps annotation names
Change: `archive/E072-followups.md`.
Done when:
- [ ] on a served copy of streamlink step 17, `hrono tree estimate
      streamlink --sections 0` and the Set up page give 0 calls as the
      expected figure of a quiet sync (no "about 60"), and
      `?sections=0` prices no leaf brief at the low end; `hrono tree
      estimate <built tree>` without sections names `--sections N`, not
      `?sections=N`
- [ ] a metered lookups build's basis says lookup turns are not counted
      in its price (or counts them, measured on one metered-shaped ledger)
- [ ] removing `from typing import Optional` while `def f(x:
      Optional[int])` stays, or `Final` while `X: Final = 1` stays, is
      judged, not `mechanical`, unless the module has `from __future__
      import annotations` (`summarize/mechanical.py:157,181`, tests that
      fail on 69910f2's gate)
- [ ] the uk ledger basis says "виклику опису на тему"; docs/summarization.md
      and docs/architecture.md lines fit 80 columns; docs/api.md says
      "refused with 400"

## Out of scope
- New Runs page features.

## Tried

## Log
- 2026-11-13 po: created from O4, O7 and three backlog files.
- 2026-11-13 po: ticket 5 added from the E067 qa followups (same dashboard settings area, after E067 merges).
- 2026-11-14 po: t1 and t4 gain E074's sync outcome totals and uk stage words (D35).
- 2026-11-14 po: t4 gains E070's 390 px run page followup (D36).
- 2026-11-14 po: t6 from E072's qa followups (D37).
- 2026-11-14 dev: round 1 started, tickets 1-3.
- 2026-11-14 dev t1: built (stopped-and-rerun sync test with the real worker + ledger; mutation: whole_job off -> test fails; topics_left sum off -> test fails). Real-app drive of the page: with t3.
- 2026-11-14 dev t2: bcreg v18 copy (~/hrono-eval/db/hrono-v18.db, 7592 distinct condensations), served: Home median of 8 loads 0.122 s before, 0.062 s after (cold first load 0.44 s both; the epic's 0.55 s); moving_sections alone 0.090 -> 0.032 s; plan identical (378 moving, 524 calls, 467 older, $35.05) vs main's code on the same copy. Time went to loading texts and a per-text embeddings lookup, not the N+1 alone: one SQL statement with a sha256 function now. Mutation: embedded-check off -> new test fails.
- 2026-11-14 dev t3: moving line now '{n} sections move to their condensation's topic' (en, uk). ui-check on the bcreg copy Home (en, uk; 1280/390, light/dark): 0 problems; uk 390 moving line on one line (dev/evidence/E073/ui). Baseline test: fixture has a real misfit (rate>0); mutation: drop_baseline off -> settle_due True, test fails.
- 2026-11-14 dev t4: 4c355f0. Drove step-6 copy (uk, 390): failed review reads 'Помилка, на перегляді теми 18' once; settle idle title, health/monitor counts in uk; maintain-run page scrollWidth 639 -> 390 (grid items min-width), long-path browser test added. ui-check uk 8 views 0 problems (en ui-check of the 3.4 MB maintain page hangs, measured with playwright instead). Mutations: min-width css off -> browser test fails.
- 2026-11-14 dev t5: 005772f. Step-18 copy served: refused source delete in uk names the tree with a link, no CLI command; tree rm + source rm drops 1534 condensation-text/path vectors the old code left (0 of its hashes remain; other sources' stay, test). Mutations: _add_unused_derived off -> test fails; validation before rename off -> test fails.
- 2026-11-14 dev t6: 36bed3b. Step-17 copy via CLI: estimate --sections 0 = 0 calls ($0.00 to $6.68), --sections 15 = 63 calls, no sections names '--sections N'. Set up page of a built tree shows no estimate at all (no 'about 60'). Mutations: expected=0 off, zero plan off, gate check off -> tests fail.
- 2026-11-14 dev: fast suite 2450 passed. Handed to qa.
- 2026-11-14 qa r1: fail at 904c602. Drove a flask-copy sync (60 files changed, fake models, real served app) killed with SIGKILL mid-brief and mid-judge, restarted, reclaimed: judged/briefed/condensed match the ledger, the judge cut shows the since-restart line (en, uk), but the brief cut's What it did and `jobs get` say "7 briefs written" (ledger 19 brief + 12 upper, journal 22 briefs) and brief-upper says "nothing to do" over 12 calls. Re-ran dev's whole_job-off mutation (test fails). bcreg v18 moving_sections 0.112 -> 0.035 s, 378 both; Home warm 0.075 s. Maintain page 390 px en/uk light/dark (Playwright; ui-check hangs on 5.9 MB). qa fixed the Spent card price note overflow (904c602, 636 px at 390). Full suite 2658 passed. Followups: backlog/E073-followups.md.
- 2026-11-14 dev r2: fixes for qa r1 (see commit). Tree diff of a reclaimed job comes from the change journal (changes.during, equals the snapshot diff in a new test); brief-upper and adopt stages now report briefed and the ledger adds earlier upper briefs; docs/architecture.md and docs/dashboard.md say a re-queued run reports the whole job and the since-restart line. Drive: the stopped-and-run-again sync test's job db served with the real `hrono serve`: Runs page headline reads "3 briefs written" (2 brief + 1 upper) after a server restart; stage lines 2 and 1. Mutations: tree replacement off -> test fails; brief-upper ledger mapping off -> unit test fails; briefed dropped from _brief_upper_levels -> test fails. Fast suite 2452 passed.
- 2026-11-14 qa r2: pass at be4d7a9. Drove two flask-copy syncs (60 files, fake openai-compatible models, real hrono serve) SIGKILLed mid-brief (15 brief rows) and mid-upper, restarted, reclaimed: What it did and `hrono jobs get` say 24 briefs written = briefs table = New 7 + Rewritten 17; judged 8 (16 rows), condensed 73 (73), brief 25 (25), brief-upper 3 + adopt 2 (10 rows, every fake upper answer retried by the gate); the upper cut shows the since-restart line in en, uk and the CLI. Re-ran dev's mutation (journal tree diff off -> stopped test fails). bcreg v18 moving_sections 0.035 s, 378. ui-check run page and runs list en/uk 0 problems. Fixed: ruff E501 in jobs/earlier.py and a broken doc wrap (be4d7a9). Full suite 2660 passed. Followups: backlog/E073-followups.md.
- 2026-11-14 po: accepted at be4d7a9. O4 holds for the curator: a reclaimed sync's What it did and `jobs get` give the briefs written (24 = briefs table), judged and condensed equal the ledger, the cut-in-upper run shows the since-restart line in en, uk and the CLI; Home's moving plan is one query (0.112 -> 0.035 s on bcreg, plan unchanged); the run page fits 390. Stage lines that count gate retries, the monitor double count, "26 of 24" and the shared helper go to E076 t5; uk Home's English attention items to E076 t4 (D41).
- merged to main at 73ea757
