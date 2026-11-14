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
