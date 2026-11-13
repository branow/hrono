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

## Out of scope
- Live price lookups; per-provider price tables beyond today's.

## Tried

## Log
- 2026-11-13 po: created from O4 and two backlog files.
- 2026-11-13 po: t4 (condense at low effort, D29) and t5 (quiet webERP sync) added from E069 followups and E071 dev's finding.
