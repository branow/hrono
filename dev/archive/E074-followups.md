# E074 followups (qa round 2)

Round 1's six lines were folded into the D33 reject and fixed in round 2.

- A sync's adopt stage runs `brief` again over the topic the brief stage just left, so one stuck claude call costs two 300 s timeouts per sync (served drive: 10.5 min for one topic), and adopt drops that run's `topics_left`. `src/hrono/tree/sync_chain.py:211`. Fix: adopt briefs only briefless topics, or skips topics the run already left.
- A sync's own outcome carries no `left`/`topics_left` total: the run page's summary and the first CLI line say "9 briefs written" only; the stage line (run page Stages card, and the CLI since qa 8554b4a) is the only place that says a topic was left. `src/hrono/tree/sync_chain.py:318`. Fix: sum the stages' `left` and `topics_left` into `_outcome`.
- `test_brief_timeout` stubs a claude that never answers for every topic; "the job finishes the rest" on the real SDK is shown only on fakes (`test_brief_upper.py` Timeout). `tests/summarize/test_brief_timeout.py:25`. Fix: a stub that hangs on one marker, as qa's served drive did.
- On the uk run page the health and monitor stage lines read "1 stale" and "9 measured" in English (keys with no COUNTED entry fall to `_unnamed`). `src/hrono/server/outcome.py:170`. Fix: COUNTED entries and uk strings for `stale` and `measured`. Pre-existing.

Folded 2026-11-14 (D35): line 1 and 3 into E072 t6, lines 2 and 4 into E073 t1 and t4.
