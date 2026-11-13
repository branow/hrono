# E071 followups (qa round 1, 2026-11-13)
- webERP t2 judge calls rose 153 -> 177 on the branch, "cause not investigated" (`docs/evaluations/2026-11-weberp/README.md:886`); likely the section repair now runs before propagate, so the 10 migrated sections' leaves are judged before they are briefed; confirm from the job's propagate result and say so in the README.
- `repair` with `scope.dirty` holding a non-number (POST /jobs, debug route) fails the job on `int(n)` with a bare ValueError (`src/hrono/cluster/repair.py:97`); refuse it with a named error or ignore non-ints.
- docs/api.md does not list `repair`'s `scope.part` (`sections|topics`) and `scope.dirty` (`docs/api.md:200`); add them next to the op list.
- `docs/evaluations/2026-11-weberp/harness/sync_replay.py` is not ruff-formatted and has 2 lint errors; run ruff on it.
- `health/upgrade.py:84`: `upper += len(above)` counts an upper topic twice when it is also in `older` (older prompt) and above a split; count the union.
- dev's hand-off says "see question" for T3 but no question was filed in dev/questions.md.
- (qa round 2) `repair` accepts any `scope.part` (a typo such as `topic` runs both halves) and checks `scope.dirty` only when the topic half runs (`src/hrono/cluster/repair.py:87`); refuse an unknown part with a named error, as `dirty` is.
- (qa round 2) the webERP README table still heads its E071 column `bcc4be2` with the round-1 counts (31 parents, 177 judge calls) while the text below gives the final head's 21 and 118 (`docs/evaluations/2026-11-weberp/README.md:878`); make the table the last run.
