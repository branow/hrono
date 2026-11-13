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

## Out of scope
- New Runs page features.

## Tried

## Log
- 2026-11-13 po: created from O4, O7 and three backlog files.
