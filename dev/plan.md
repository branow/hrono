# Plan: go through the backlog and fix the app
Approved: 2026-11-15 (E079 and the recheck, run with 500k tokens; first approved 2026-11-14; the plan approved 2026-11-13 is done)
Estimate: 8 epics, about 11.6 h and 2.02M output tokens, 1 at a time
Left (2026-11-15): E081 (1.5 h, 150k) and the scoped acceptance recheck (0.5 h, 100k): 2.0 h
and 250k output tokens

## What changed since the approval (2026-11-14, D47)
Every approved epic (E067-E078) is merged. Acceptance pass 3 found every
outcome holding and one gap: the fast suite hung near its end in 1 run of
6 (pass 2 saw the full suite do it once), so the "fast suite under 90 s"
bar does not hold every run. This adds one epic the approved plan did not
have, so it needs your yes:

| # | Epic | What the user gets | Outcome | Tickets | Hours (build + verify + merge) | Tokens |
|---|------|--------------------|---------|---------|------|--------|
| 13 | E079 | the suite finishes every run; a stuck test fails within 60 s and names itself | quality bar (suite) | 2 | 0.75 + 0.3 + 0.1 | 150k |
| 14 | E080 | the serve log shows no traceback while the model loads; the estimate says "1 section", "no model call" at 0, refuses absurd sizes; a native hang dumps stacks | O4, O7 asked | 3 | 0.75 + 0.15 + 0.1 | 130k |
Then: a scoped acceptance recheck (0.5 h, 100k).
Total left: E079 merge (0.1 h, 10k) + E080 (1.0 h, 130k) + recheck (0.5 h,
100k) = 1.6 h and 240k output tokens. The last run halted with 231k
tokens left, so it needs a new token budget of at least 250k.

## The approved plan (done)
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
| 5 | E072 | fewer second asks; estimates contain the real cost; condense at low effort checked; a quiet webERP sync calls nothing; a `none` verdict keeps the brief; adopt leaves a left topic | O4, O2, O5 asked | 6 | merged 591162b | spent |
| 6 | E073 | Runs counts the whole reclaimed job and a sync's left topics; Home loads fast; E064/E066/E067 copy fixed | O4, O5, O6, O7 asked | 6 | merged 73ea757 | spent |
| 7 | E074 | stopping the server ends claude processes; a timeout or cut reply leaves the item; reasoning models keep their verdict | O5 asked | 3 | merged 58acfeb | spent |
| 8 | E067 | remove and rename trees and sources cleanly; Sources shows which tree reads what | O6, O7 asked | 5 | merged ad8bad0 | spent |
| 9 | E075 | an upgrade's owed section moves are announced; the streamlink step 6/16 figures measure the right commits | O2, O4 asked | 3 | merged c128105 | spent |
| 10 | E076 | rename CLI says words; Sources reads at 390; no SyntaxWarning; estimate CLI refuses -1, prints <$0.01; a reclaimed run's stage lines count once | O4, O6, O7 asked | 5 | merged 115b3e1 | spent |
| 11 | E077 | Home announces an upgrade at once and whole; Sources path and uk Spent fit 390; a kept brief is not counted; the manual-split flake fixed | O4, O6, O7 asked | 4 | merged 44c80f6 | spent |
| 12 | E078 | Home's moving line says "placed again", not "move"; a sub-cent price reads "up to"; a 0-section estimate is $0.00 | O4, O7 asked | 2 | merged 617a239 | spent |
Then: acceptance as a new user on copies of the flask, webERP and streamlink trees (about 1 h, 250k).
Hours left: E079 and the scoped acceptance recheck, 1.65 h, 250k.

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

Acceptance pass 1 (early, D38-D40): five gaps. The replay harness and an
upgrade's unannounced first sync go to E075; rename CLI copy, Sources at
390, the SyntaxWarning and E073's qa round-1 followups go to E076. Both
start after E073 (shared files): +3.1 h, +470k, inside the plan.

E073 accepted (D41): its qa r2 followups go to E076 t5 and the uk Home
attention items to E076 t4: +0.35 h, +60k, inside the plan.

E075 accepted (D42): its qa followups, E076 qa r1's four small gaps and
the manual-split flake become E077, after E076 (shared files): +1.55 h,
+190k, inside the plan.

E076 accepted at f567d80: its one open followup (op='insert') is already
E077 t4; nothing added.

Model calls: per epic at most 10 real brief, review or upper calls and 150
real judge calls, on copies of stored trees, never a rebuild (D22, Q4).

E077 accepted (D43): its qa minors stay in backlog/E077-followups.md;
acceptance also checks a flask copy's owed-moves notice against one
replayed sync. Nothing added.

Acceptance pass 2 (D45): every outcome holds; two gaps (Home's moving
line overstates, a 0-section estimate's $1.00 high end) and webERP's
"<$0.01–" price wording become E078: +1.25 h, +210k, inside the plan.

E078 qa r1 ruled (D46): the moving line may wrap at 390; nothing back to
dev. Left: E078 review and merge (about 0.1 h, 10k); the scoped
acceptance recheck (0.5 h, 100k) waits on tokens (249k left, halted).

E078 accepted at ddeea7e (2026-11-14): its four qa minors stay in
backlog/E078-followups.md. Left: its merge (0.1 h, 10k) and the scoped
acceptance recheck (0.5 h, 100k), which waits on tokens (236k left, halted).

E078 merged at 617a239 (2026-11-14): every planned epic is in done/.
Left: the scoped acceptance recheck (0.5 h, 100k); the run is halted on
tokens (231k left), so it needs a new token budget to run.

Acceptance pass 3 (D47): every outcome holds; the suite hang becomes
E079 (above); the copy minors stay in backlog/E078-followups.md.

Not in this plan (proposals): none.
Needs you:
- Q4 in questions.md (the run goes on with a).
- Human checks: the sampled `mechanical` verdicts (E070, list redone
  from the right commits in E075 t2); the three
  condense pairs at default and low effort (E072, `dev/evidence/E072/`); full re-runs
  of the webERP and streamlink evaluations with real models; the bcreg
  rebuild (Q3); one sync on a metered Anthropic key.

2026-11-14 run approved (300k tokens): the workflow halted before any
start (one epic is budgeted at 400k, more than is left). E079 waits in
todo/; it needs about 150k plus 100k for the recheck.

2026-11-15 run approved (500k tokens): E079 starts now; then the scoped
acceptance recheck. Left: 1.65 h, 250k.

2026-11-15 E079 accepted at ba2ffcd (D48): the signal method stays; no
hang in 30 fast and 5 full runs. Early acceptance pass 1's gap (serve
traceback while the model loads) and the E078/E079 followups become E080
(3 tickets), started now: +1.0 h, +130k, inside the plan.

2026-11-15 E080 accepted at 9953c58: every planned epic is accepted or
merged. Its four copy minors stay in backlog/E080-followups.md. Left: the
E080 merge (0.1 h, 10k) and the scoped acceptance recheck (0.5 h, 100k),
inside the 417k left.

2026-11-15 E080 merged at 9d5c75b: every planned epic is in done/. Left:
the scoped acceptance recheck (0.5 h, 100k), inside the 412k left. E080's
four copy minors stay in backlog/E080-followups.md.

2026-11-15 acceptance pass 2 (scoped, D49): every outcome holds; the
suite still hangs in 2 of 8 runs (a test writes on the app's injected
connection while its worker polls it, in C code no signal reaches). It
becomes E081 (3 tickets, infra), started now: 1.0 + 0.4 + 0.1 h, 150k.
Then the scoped acceptance recheck (0.5 h, 100k). Left: 2.0 h and 250k,
inside the 390k left.

2026-11-15 E081 accepted at 9762c9c: the suite ended in 30 of 30 fast
and 5 of 5 full runs on a clean clone, 46-56 s. Its four test-hygiene
minors stay in backlog/E081-followups.md. Left: the E081 merge (0.1 h,
10k) and the scoped acceptance recheck (0.5 h, 100k), inside the 334k
left.

2026-11-15 E081 merged at 0cf3aa1: every planned epic is in done/. Left:
the scoped acceptance recheck (0.5 h, 100k), inside the 331k left. The
E080 copy minors and E081 test-hygiene minors stay in backlog (polish,
no epic of their own).
