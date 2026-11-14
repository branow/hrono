# Home says 287 sections move; the sync moves 64

Found by acceptance pass 2 (2026-11-14), scoped pass on 4c024fe. The check
E077's po review asked for (`backlog/E077-followups.md`, last item).

**What the user did.** Served a copy of the flask bench
(`~/hrono-bench/db/hrono.db`) on today's main and opened Home for tree
`flask`. Then synced a copy of that served database (prompts as the server
seeded them) at its own commit, every text model a fake
(`docs/evaluations/2026-11-weberp/harness/sync_replay.py` adapted to flask,
`--snapshot` = the served copy).

**What happened.** Home (en and uk) says "The next sync rewrites part of
this tree: 19 briefs were written by an older prompt; 287 sections move to
their condensation's topic ... about 21 model calls, about $1.26". The
sync made 24 calls (18 brief, 6 brief-upper), split 4 topics, migrated
none, and 64 of the 290 sections ended in a different topic. A second sync
made none. bcreg v18 says "378 sections move" the same way.

**What they expected.** The number of sections that will change topic, or
words that say what the 287 are (sections whose condensation is not yet
embedded, so they will be placed by it), not 287 of 290 sections moving.
The calls (21 said, 24 made) are close enough.

**Where it comes from.** `health/upgrade.py` `moving_sections` counts
condensations with no embedding; `_parts.html:126` prints that count as
"sections move to their condensation's topic" (docs/dashboard.md:67 says
the same). Evidence: `dev/evidence/acceptance-2/flask-served-quiet.json`.
