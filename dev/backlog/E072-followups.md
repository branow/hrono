# E072 followups left for an epic in their area (the rest went to E073 t6, D37)

- On the served bench copy the worker's 30-day prune drops every job at start, so flask's estimate basis flips from "this tree's own ledger" to the shipped ratios between two requests (`src/hrono/onboarding/rates.py:_ledger`); a tree column on `llm_calls` would keep the tie.
- Each repair pass re-measures every leaf (`monitor.refresh(... leaves(...))`, `src/hrono/cluster/repair.py:134`), a full monitor pass up to 5 times on a large tree; measure only the leaves the pass touched and their neighbours. Measure a sync's repair time on bcreg before changing it.
