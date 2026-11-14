# A stored webERP tree's first quiet sync makes 63 unannounced calls

Found by acceptance pass 1 (2026-11-14), early pass on ef3498f.

**What the user did.** Served a copy of `~/hrono-weberp/db/snap-842d073.db`
on today's main and opened Home and Health for tree `weberp`. Then synced a
copy at its own commit three times
(`docs/evaluations/2026-11-weberp/harness/sync_replay.py <dir> 842d073 --syncs 3`).

**What happened.** Home shows no "The next sync rewrites part of this tree"
notice (the flask copy shows one: "about 21 model calls, about $1.32");
Health says "Every topic has a brief that holds". The first sync, with no
file changed, makes 63 model calls: judge 22, brief 25, brief-upper 11,
insights 5; repair migrates 10 sections and reparents 4 topics. Syncs 2
and 3 make none. On this tree (lookups and insights on) that is roughly
$15-20 at API prices that nothing announced.

**What they expected.** Quality bars of the run: a sync with no source
change makes zero calls, and a stored tree's first sync after an upgrade
has its cost announced (the E064 notice) when it rewrites briefs.

**Where it comes from.** The section moves a stored tree still owes
(docs/evaluations/2026-11-weberp/README.md, "A repeat sync (E072)": "the
model calls of the first sync are the moves a stored tree still owes").
The upgrade notice (`health/upgrade.py`) does not count sections repair
will migrate on this tree, nor the judge, brief and insights calls their
leaves then cost. Evidence: `dev/evidence/acceptance-1/weberp-repeat.json`.
