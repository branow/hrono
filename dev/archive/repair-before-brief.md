# A sync repairs sections before it writes briefs, so no topic is briefed twice

Decided by the user 2026-11-13.

- Today (`src/hrono/tree/sync_chain.py:89-150`): update -> propagate ->
  brief -> brief-upper -> embed -> monitor -> repair -> adopt (-> repair ->
  adopt). Repair splits, migrates and dissolves AFTER the bottom-level briefs
  are written, so a topic it splits or takes a section from is briefed again
  in adopt, and the brief written minutes before is thrown away; the topics
  above are rewritten twice too.
- Seen: adding the threads source to webERP, 33 + 12 splits and 221
  migrations after the briefs: 384 brief calls, $80.55, adopt 3577 s +
  1638 s (`docs/evaluations/2026-11-weberp/README.md:347-356`,
  `docs/evaluations/2026-11-heterogeneous/README.md:60-88`). Small syncs:
  webERP t2 migrated 10, t3 3.
- Want: the section part of repair (split, migrate, dissolve: section
  vectors only) runs right after update, before propagate, so the judge and
  the brief stage see the final topics and each is briefed once. The topic
  part (`migrate_children`: a topic moving parent, which compares brief
  vectors) stays after the briefs. The condensation embed the monitor needs
  (`moving_sections`, baseline drop) moves before it.
- Check: a sync whose change splits a topic writes each new topic's brief
  once (test on the call count); docs/architecture.md stage list updated.

(po 2026-11-13: folded into E071 ticket 1)
