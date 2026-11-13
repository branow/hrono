# A sync over an unchanged webERP copy is never quiet

Found by E071 dev, 2026-11-13, replaying syncs of `snap-842d073` at its own
commit with fake text models (`docs/evaluations/2026-11-weberp/harness/sync_replay.py`).

- `update` finds 3 files changed on every sync whatever the commit
  (`sql/demo.sql`, `sql/mysql/upgrade2.9-2.9a.sql`,
  `companies/weberpdemo/reportwriter/labels.xml`): `diff.diff` returns them
  each time and `changed` is true. Excluding them stops it.
- With them excluded, main still migrates 3 sections and moves 7-10 children
  at level 1 on each repeat sync, calls 4 briefs and 5 brief-uppers; most of
  the moved children hold an attached-by-proximity edge (30 of 130 at level 1
  are attached), so the review of attached children keeps moving a few
  per sync until it settles. A literal "sync with no source change moves
  nothing and calls nothing" does not hold for this tree on main either.
- Why it matters: E071 ticket 3's check, and any claim that a quiet sync
  pays nothing, cannot be measured on this copy until both are understood.
