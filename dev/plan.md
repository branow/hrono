# Plan: go through the backlog and fix the app
Approved: 2026-11-13 (/autodev:run go)
Estimate: 8 epics, about 11.6 h and 2.02M output tokens, 1 at a time
Left (2026-11-14, E072 accepted): 2 epics (E072 merging, E073), about 2.8 h and 575k (acceptance included)
Based on: the insights run's epics E063-E066 (2026-11-03, board log): 25-45
min from start to merge for 2-3 tickets, 115-145k output tokens each (retros),
so about 12 min and 45k per ticket; real-model measurement (E069-E071) and
the sync rules nobody has changed before add a rework round where marked.

| # | Epic | What the user gets | Outcome | Tickets | Hours (build + verify + merge + rework) | Tokens |
|---|------|--------------------|---------|---------|------|--------|
| 1 | E068 | a sync rewrites every changed topic's brief and no other; no-change syncs cost nothing | O1, O7 asked | 4 | merged 3fa5d96 | 303k spent |
| 2 | E069 | the judge sees the change and can say none; minor stops at the parent; judge in parallel, capped | O2 asked | 6 | merged 9d94da5 | spent |
| 3 | E070 | a format, lint or typing commit rewrites nothing; steps 6 and 16 measured; the gate never clears a class field change; the judge sees the hunk of a long section | O2 asked | 6 | merged 98fe278 | spent |
| 4 | E071 | a sync briefs each topic once and moves no topic on a re-brief alone | O3 asked | 5 | merged 15f8676 | spent |
| 5 | E072 | fewer second asks; estimates contain the real cost; condense at low effort checked; a quiet webERP sync calls nothing; a `none` verdict keeps the brief; adopt leaves a left topic | O4, O2, O5 asked | 6 | accepted 69910f2, merging | spent |
| 6 | E073 | Runs counts the whole reclaimed job and a sync's left topics; Home loads fast; E064/E066/E067 copy fixed | O4, O5, O6, O7 asked | 6 | 1.1 + 0.6 + 0.05 = 1.75 | 320k |
| 7 | E074 | stopping the server ends claude processes; a timeout or cut reply leaves the item; reasoning models keep their verdict | O5 asked | 3 | merged 58acfeb | spent |
| 8 | E067 | remove and rename trees and sources cleanly; Sources shows which tree reads what | O6, O7 asked | 5 | merged ad8bad0 | spent |
Then: acceptance as a new user on copies of the flask, webERP and streamlink trees (about 1 h, 250k).

Order (one at a time): E068, E067 (started beside it), E069, E070, E071,
E072, E073, E074, then acceptance (D23, D24). E069 gained E068's frozen
migration formula and the failing setup test (t5, t6); E070 a fake model
server fixture for sync tests (t4): +0.5 h, +100k, inside the plan. E073
gained E067's qa followups (t5: uk refusal copy, rename after validation,
default_tree named, leftover vectors): +0.25 h, +50k, inside the plan.
E069's followups (D30): E070 t5 hunk window, E072 t4 condense at low
effort and t5 quiet webERP sync, E074 t3 reasoning-model cap: +0.9 h,
+160k, inside the plan.
E071 qa round 1 (D31): T3 ruled, T5 adds the migration rename and qa's
followups: +0.2 h, +20k, inside the plan. E071 accepted; its two round-2
followups and E070's `none` finding (D32, t6) go to E072: +0.3 h, +50k,
inside the plan.

E074 review (D33): back one round; brief and upper leave a timed-out topic
like condense, plus qa's five O5 followups: +0.45 h, +90k over its row,
inside the plan.

E070 ruling (D34): T3 records step 6 (real judge) and step 16 (dry run)
as measured, no more judge calls; t6 adds qa's three gate false yeses and
the haiku-5-5 price row: one round, +0.75 h, +100k, inside the plan.

E074 accepted (D35): its four round-2 followups go to E072 t6 and E073
t1, t4: +0.3 h, +45k, inside the plan.

E070 accepted (D36): its two round-2 followups go to E072 t6 (TYPE_CHECKING
gate) and E073 t4 (run page at 390): +0.25 h, +40k, inside the plan.

E072 accepted (D37): its qa followups go to E073 t6 (quiet-sync
estimate, gate annotation names, copy): +0.35 h, +60k, inside the plan.

Model calls: per epic at most 10 real brief, review or upper calls and 150
real judge calls, on copies of stored trees, never a rebuild (D22, Q4).

Not in this plan (proposals): none.
Needs you:
- Q4 in questions.md (the run goes on with a).
- Human checks: the 6 + 2 sampled `mechanical` verdicts (E070); the three
  condense pairs at default and low effort (E072, `dev/evidence/E072/`); full re-runs
  of the webERP and streamlink evaluations with real models; the bcreg
  rebuild (Q3); one sync on a metered Anthropic key.
