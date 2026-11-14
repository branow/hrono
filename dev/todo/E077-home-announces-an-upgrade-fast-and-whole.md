---
id: E077
title: Home announces an upgrade's first sync fast and whole, and the last phone and count gaps close
priority: high
kinds: [backend, ui, perf]
depends_on: [E075, E076]
outcomes: [O4, O6, O7]
journeys: [J4, J7]
waits_on: []
---

## Goal
A curator who upgrades hrono opens Home on a stored tree and must see the
next sync's cost at once, and see all of it. After E075 the first Home view
of a never-synced stored tree takes 5.9 s on webERP `snap-842d073` and
12.6 s on the threads copy, again after every server restart (the answer
is cached in memory). The owed-moves plan leaves out insights calls (the
webERP first sync made 5) and is asked only when no brief is older and no
section moving, so a tree with both misses the moves; its "See which
briefs" link lands on "Every topic has a brief that holds". Beside it,
E075 and E076 qa left four small gaps a user meets: Sources cuts a long
location at 390, uk Home's Spent note is clipped, a reclaimed run can
count a judged-and-kept brief as written, and one manual-split test flakes
(D42).

## Build on
- E075's `repair.owed_moves` and `health/upgrade.py` `_owed`, `plan`,
  `_priced`; E073's Home rewrite-plan query. Keep the answer in the
  database keyed by tree state (a small table via the migration runner, or
  an existing per-tree cache table if one fits), filled by the worker
  after a server start or a tree change, never on the request path; Home
  shows "checking" until it is there. Rejected: a longer in-memory cache
  (gone on every restart, which is when an upgrade is first seen).
- Insights pricing: the existing estimate's insights term
  (`onboarding/estimate.py`), not a new formula.
- `server/config_view.py` `_short`, `overview.html` Spent card,
  `jobs/earlier.py` `_briefs_before` (E076 r2 windows).

## Design
- Home before the owed answer is known: the rewrite card reads "Checking
  what the next sync rewrites..." (uk the same), no numbers; never a
  spinner that blocks the page.
- An owed-moves-only notice: no "See which briefs" link, or a link to
  Health's moves line. A notice with older briefs and moves lists both
  bullets with one call range and price.
- Sources at 390: the whole location wraps (`overflow-wrap: anywhere`);
  1280 keeps `_short` with the whole path as its title.

## Tickets

### 1 Home never waits on the owed-moves pass
Done when:
- [ ] served copy of webERP `snap-842d073` and of the threads copy, fresh
      server start: Home's first view under 1 s (timed, 3 views), shows
      "checking", and within a minute shows the same 10 sections and range
      as E075 on webERP; after a restart the answer is back without a new
      pass (log or timing shows it)
- [ ] a sync, or a tree whose state changed, gets a fresh answer, never the
      old one (test); the pass never holds the write lock (E075's test
      still passes)

### 2 the plan counts every call the moves cause
Done when:
- [ ] on the webERP copy the range includes insights calls and still
      contains the real first sync's 63 calls; the README quotes the
      page's figure ("<$0.01" form, `docs/evaluations/2026-11-weberp`)
- [ ] a test tree with an older brief and an owed move shows both bullets
      in one notice; an owed-moves-only notice has no link to "Briefs to
      rewrite"; en and uk, 390, light and dark
- [ ] flask copy notice unchanged; a freshly built tree shows none (test)

### 3 phone copy: Sources and Spent fit
Done when:
- [ ] Sources at 390 on the flask copy with a source over a 120-character
      path shows the whole path, no horizontal scroll; 1280 unchanged
      (ui-check en/uk, light/dark)
- [ ] uk Home at 390 on a run priced with an unpriced model shows the whole
      Spent no-price note, no clip
- [ ] `tests/client/test_error_detail.py` has no unused import

### 4 counts and tests that hold
Done when:
- [ ] a reclaimed run where a topic was judged and kept (journal update,
      no insert) counts no brief written for it (test with real sqlite;
      count `op = 'insert'` or the equivalent on the E076 windows)
- [ ] `tests/server/test_manual_split.py::test_a_topic_that_does_not_divide_is_refused_and_left_intact@umap`
      passes 20 runs in a row under `pytest -n auto` (fixture made
      deterministic, or the topic shape fixed); the cause in the Log

## Out of scope
- Repair's re-measure cost and the prune basis flip (`backlog/E072-followups.md`).

## Tried

## Log
- 2026-11-14 po: created from backlog/E075-followups.md, E076-followups.md and flaky-test_manual_split.md (D42).
