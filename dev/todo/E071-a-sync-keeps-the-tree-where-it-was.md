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
Done when:
- [ ] a copy of `snap-842d073` opened with this code and synced with no
      source change moves no topic and makes zero calls

### 4 webERP t2 changes fewer parents
Done when:
- [ ] a copy of `snap-842d073` synced to `2d8fa77` with fake text models
      changes fewer parents than today's main on the same copy with the
      same models; both counts and brief calls in the Log and in
      docs/evaluations/2026-11-weberp/README.md

## Out of scope
- Re-clustering stored trees; the bcreg rebuild (Q3).

## Tried

## Log
- 2026-11-13 po: created from O3 and two backlog files.
