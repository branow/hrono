# A reclaimed job's result reports only its last run

- Seen: webERP t2 sync result says judged 3, briefed 51, while the ledger
  holds 162 judge and 118 brief calls for the job; the threads sync says
  judged 0, briefed 5 against 150 judge and 384 brief calls
  (`docs/evaluations/2026-11-weberp/syncs/*.txt`).
- Expected: a job reclaimed after a restart reports the whole job's work
  (or says it covers the part after the restart), so Runs and the CLI do
  not under-report what a sync did and cost.

(po 2026-11-13: folded into E073 ticket 1)
