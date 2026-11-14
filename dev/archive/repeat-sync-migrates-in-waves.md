# A repeat sync of an unchanged tree still migrates sections in waves

Found by E072 dev (t5), 2026-11-14, `docs/evaluations/2026-11-weberp/harness/sync_replay.py --syncs 6`
on a copy of `snap-842d073` at its own commit, fake models.

- No file is reported changed any more (the encoded-section fix), but the
  section repair moves sections in waves: sync 1 migrates 10, sync 2 migrates 3,
  sync 3 migrates 2, then none. Each wave changes the member set of two topics,
  so syncs 2 and 3 still make 4 judge, 4 brief, 3 brief-upper and 2 insights calls.
- `cluster/repair.py` `_repair_sections` runs one pass over the leaves per sync;
  a move makes another topic's misfit rate cross the threshold on the next one.
- Why it matters: "a sync with no source change calls nothing" holds only from
  the fourth sync on this copy. Option: repeat the pass in the same sync until
  nothing moves (bounded), so the calls are paid once.


Fixed by E072 r2 (31c3bb1): repair repeats the section pass, bounded at 5.
