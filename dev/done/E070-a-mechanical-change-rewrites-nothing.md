---
id: E070
title: a format, lint or typing change rewrites no brief
priority: high
kinds: [backend, perf]
depends_on: [E069]
outcomes: [O2]
journeys: [J4]
waits_on: []
---

## Goal
A curator whose repository gets a linter or type-checker upgrade pays
today about half a build for briefs that say the same thing (streamlink
step 6: 51.4%, step 16: 56.6%). The user ruled (2026-11-13) that such a
change is `mechanical`: it rewrites nothing, like `none`, and is logged as
its own word. Built after E068 and E069, then measured.

## Build on
- research/change-impact-judging.md. A non-model gate first: parse the
  old and new span and compare normalised trees, as Black's safety check
  does (`ast.compare`, Python 3.13, no new dependency). Normalise: drop
  type annotations and `# type:` comments, compare imports as a sorted set,
  whitespace-normalise only docstrings the brief does not quote. Other
  languages: tree-sitter (already a dependency) node types plus leaf text,
  comment nodes skipped. A parse failure, or a changed comment or docstring
  the brief quotes, goes to the judge, never to `mechanical`.
- Per span, not per commit: a leaf whose changed sections all pass the
  gate is `mechanical` with no call; otherwise the judge sees only the
  sections that differ.
- The judge itself may answer `mechanical` (new verdict word in the prompt;
  old default's hash on the upgrade list).
- The leaf's member signature moves (content changed); its brief stays.
- Rejected: difftastic, GumTree (diff output, not a verdict; rename
  tolerance is wrong here); `.git-blame-ignore-revs` as proof.

## Tickets

### 1 equal normalised syntax is `mechanical` with no call
Done when:
- [ ] tests: reformat, import reorder, added annotations -> `mechanical`;
      a renamed argument, a changed default, a docstring the brief quotes,
      unparsable text -> judged
- [ ] the verdict log says which gate decided (`ast-equal` or `judge`)

### 2 the judge can answer `mechanical`
Done when:
- [ ] `mechanical` rewrites nothing, adds no drift, and shows as its own
      word in the run's verdict counts (CLI and Runs page)
- [ ] docs/summarization.md says the verdicts and the gate

### 3 steps 6 and 16 recorded as measured (ruled D34)
Change: no new real judge calls (qa spent 99 of D22's 150) and no gate-off
replays. Write what was measured into
docs/evaluations/2026-11-incremental/README.md and commit qa's
`data/replay-real/step6-on.json` beside it (untracked in the worktree).
Done when:
- [ ] README: step 6, real judge, gate on: 48 topics changed, 6
      `mechanical` (ast-equal), judge none 16 / minor 13 / major 13 and 0
      `mechanical`, 96 judge calls and their cost, 42 leaf + 17 upper
      brief calls against the original 33 + 7 ($6.25, 51.4%); step 16,
      fake judge, gate on: 38 topics, 2 `mechanical`, 36 judged. It says
      plainly that both steps hold real changes next to the tool bump, so
      the gate clears only the true mechanical diffs, and that the saving
      left is D32's `none` adopt (E072 t6: 26 leaves on step 6, not 42)
- [ ] the 6 + 2 gate verdicts listed with their diffs for a hand check,
      rerun after t6 (say which, if any, t6 sends to the judge)
- [ ] human: the sampled `mechanical` verdicts hold against the diff

### 4 server-level sync tests use one fake model server
Change: a small fake openai-compatible server fixture (`tests/live/` or
`tests/conftest.py`) that server-level sync tests reuse, so E068's drives
(a changed leaf judged and re-briefed, three no-change syncs at 0 calls,
an unscoped embed skipping an orphan body) run in the suite on a small
generated tree, not only in a qa scratchpad (E068 followup).
Done when:
- [ ] those three drives are tests through `hrono serve` and the CLI, and
      each fails when its E068 fix is reverted

### 5 the judge sees the changed part of a long section
Change: `_used_change` (`src/hrono/summarize/propagate.py`) shows a window
around each diff hunk, not the first `_SPAN` chars of the section (E069
qa: 146 of 162 file parts on the webERP copy were cut before the hunk;
median judge prompt 36k chars).
Done when:
- [ ] on the webERP copy of t1 of E069 (snap-842d073 synced to 2d8fa77),
      every used-file part the judge gets contains its hunk; parts cut
      before the hunk and median prompt size, before and after, in the Log
- [ ] a section whose only change is past 6000 chars: the real judge sees
      that line and says minor or major when the statement quotes it
Also: remove the -shm/-wal files beside the stored step dbs in
`~/hrono-incremental/db` once no process holds them; open them only
through copies.

### 6 the gate never clears a change to what a class accepts
Change: qa's three false `mechanical` cases (backlog/E070-followups.md)
and the missing price row.
Done when:
- [ ] judged, not `mechanical`, each with a test that fails when its fix
      is reverted: `a: int = 0` -> `a: str = 0` in a class body; `a = 0`
      -> `a: int = 0` in a dataclass or pydantic model; removing
      `from typing import cast` while `cast(...)` is still called
- [ ] still `mechanical`: annotations added to function arguments and
      returns, and the step 6 noqa and import-order diffs
- [ ] `claude-haiku-5-5` has a row in `src/hrono/usage/prices.py` at the
      published rates; replay.py and the run page's Spent card show a cost
      for the step 6 judge calls, not $0 or "no price"

## Out of scope
- Rename tolerance; non-code sources (Confluence, Notion) go to the judge.

## Tried

## Log
- 2026-11-13 po: created from O2 and mechanical-change-verdict.
- 2026-11-13 po: t5 added from E069 followups (hunk window, stale -shm/-wal).
- 2026-11-13 dev r1 t1 (dcfbb8a): gate `summarize/mechanical.py`; `ast.compare` is 3.14, not 3.13, so Python is compared by `ast.dump` of the normalised tree (the same test, positions omitted). Leaf briefs now keep the section hashes of the files they were written from (`briefs.files`, migration 0057, and a backfill for briefs that still match their members): the old file text is in `contents` but nothing said which hashes it had, and a sync deletes the old sections. A mechanical verdict adopts the new members (signature, member list, files, recall passages) and keeps the brief text: `none` does not (backlog/none-verdict-still-rewrites-the-leaf.md). Migration is 0057 because E071 holds 0056. Real data caught one bug the unit tests had not: an empty `__init__.py` (index error in the normaliser); `same()` now never raises. Verified: 34 gate tests, one propagate drive per kind (reformat, imports, types, moved-in section, brief without files, looked-up file); mutations run, each failed a test: no adopt (3), no membership guard (1), imports not sorted (7), quoted comments ignored (2), parse failure counted as mechanical (3), `upsert` drops files (1), brief stage drops files (1).
- 2026-11-13 dev r1 t2 (b291701): judge prompt names `mechanical` (E069 default on the upgrade list, tested); `mechanical` count in the sync result, Runs page and Home ("topic with a mechanical change, brief kept", uk added); activity log has a "Decided by" column (`syntax check, no model` / `judge`). Real app: replay of step 5 -> 6 on a copy (fake models, fake judge): `hrono tree sync` result has "mechanical": 6, activity page lists 6 mechanical rows with the gate, Runs page the count, all the same after a server restart; the 6 briefs have the same text, a new member signature, stale 0.
- 2026-11-13 dev r1 t3 (not finished): `docs/evaluations/2026-11-incremental/scripts/replay.py` replays a step on copies (pin repo and db by copy, fake condense and brief models under their stored upstream names so nothing goes stale, real or fake judge, gate on or off). Dry runs with a fake judge that says `none`: step 6 gate on: 48 topics changed, 6 `mechanical` (ast-equal), 42 judged (84 judge calls), 42 leaf + 5 upper brief calls; 52 of 139 changed files pass the gate. Step 16 gate on: 38 topics, 2 `mechanical`, 36 judged (72 calls), 36 + 6 brief calls; 3 of 61 changed files pass. The ranges hold real changes next to the tool bump (rename chunk -> data, new validators, new try/except), so the gate clears little here; the printed diffs of the non-passing small cases were all real changes. The real-judge runs are not done: four replays need about 400 judge calls and D22 allows 150 per epic (question to PO).

- 2026-11-13 dev r1 part 2 t5 (7413c22): `_used_change` shows, for BEFORE, AFTER and DIFF, the lines around each changed place (10 lines each side, whole places only, 6000 chars a side, the first place always, the rest counted as "[...N more changed places not shown]"), not the head of the section. Measured on a copy of webERP snap-842d073 synced to 2d8fa77 (fake models, fake judge that logs prompts; same sync run with the code before and after): 96 judge prompts, 154 used-file parts. Parts with a changed line missing from their BEFORE/AFTER (cut before the hunk): 138 before, 2 after (one file, CompanyPreferences.php, 1 place of several left out, said so in the part). Median judge prompt 41859 chars before, 31840 after (max 66747 -> 48590). Test: an 800-line section with line 700 changed shows it and the lines around it, not line 1 (fails when the window start is put back to 0). The stale -shm/-wal files beside step-00..18 in ~/hrono-incremental/db were removed (no process held them; the wal files were empty); replay.py copies only the .db.
- 2026-11-13 dev r1 part 2 t4 (71f1844): `tests/fake_model_server.py` (one openai-compatible server: /v1/embeddings, chat for condense, brief, upper and judge by upstream name, per-role call counts, the texts embedded) and `tests/server/test_sync_server.py` (production app on a real port via `cli._bootstrap` and uvicorn, CLI through CliRunner against a profile, a 37-file repo built once with the real UMAP recipe, 4 s). Six drives: tree built; changed leaf judged and re-briefed (fails with `_judge` returning none); three no-change syncs, 0 text calls and 0 embedded texts (fails with the member-signature freshness test inverted); talk-back brief retried once then left over three syncs (12 calls without the settle in `_rewritable`, 2 with it); unscoped embed never sends an orphan body of a former condense model (fails with 67faac9's src reverted); reformat-only change of a .py file: mechanical 1, judge 0, brief 0, brief text kept, signature moved, update_log gate ast-equal (fails with `mechanical.same` returning False). The app runs in a thread of the test process (what `hrono serve` runs after `_bootstrap`), not a subprocess: a subprocess pays the UMAP compile (9 s) per start.
- 2026-11-13 dev r1 part 2 t3 (still open): the four real-judge replays and the ten-verdict hand check are not run; D22 gives qa 150 judge calls per epic, the four replays need about 310 (84 + 72 gate on, about the same off). No ruling came, so none were spent.
- 2026-11-13 dev r1 part 3: fast suite 2334 passed; simplify (single pass, no agents) merged one duplicated tuple; T3 real-judge runs still not run (no ruling on D22 budget), left to qa.
- 2026-11-14 qa r1 (f7075cf; dev handed off 2474505, review fixes 84ba667 and 1864970 on top): fail, ticket defect on T3. T1, T2, T4 and T5 hold: dev's drives green (116 tests); mutation imports-not-sorted fails 7 gate tests as logged; gate probed with 24 hostile cases (one more false yes, a dataclass field gained by annotation, to followups); step 6 replayed gate on with the REAL judge (96 judge calls, about $0.12 at haiku-5-5 rates): 48 topics, mechanical 6 (ast-equal), judge none 16, minor 13, major 13, judge said `mechanical` 0 times; fake brief calls 42 leaf + 17 upper against 33 + 7 in the original step 6 ($6.25, 51.4%); the 6 gate verdicts are all lint-comment or import-order diffs (data/replay-real/step6-on.json, untracked in the worktree); CLI result, Runs page, Home and activity (Decided by, filter verdict=mechanical) right in en and uk after a server restart; ui-check of Home and activity 8 views clean; T5's far change put to the real judge 3 times: major, minor, major. T3 cannot be met as written: four real-judge replays need about 330 judge calls against D22's 150 (99 spent), and steps 6 and 16 are not mechanical changes, so the gate clears 6 of 48 and 2 of 38 topics, ten mechanical verdicts do not exist (6 + 2), and "cost a small part" is false on step 6. Fixed: replay.py ruff-formatted (f7075cf). Full suite 2529 passed. Followups: backlog/E070-followups.md (2 lines added).
- 2026-11-14 po: ruled T3 (D34): record step 6 (real judge) and step 16 (dry run) as measured, no more judge calls, no gate-off replays, 6 + 2 verdicts for the hand check; t6 added from qa followups 1-3 and the haiku-5-5 price row.
- 2026-11-14 dev r2 t3 (docs commit): README section "Steps 6 and 16 with the mechanical gate" records step 6 (real judge: 48 topics, 6 mechanical, none 16 / minor 13 / major 13, 96 calls about $0.12, 42 + 17 brief calls against 33 + 7) and step 16 (fake judge: 38, 2, 36), says both hold real changes, the gate clears only true mechanical diffs, the saving left is D32's none adopt; lists the 6 + 2 verdicts; qa's step6-on.json committed. No judge calls spent, no gate-off replays. Rerun after t6 with the fake judge (replay.py 6 on / 16 on --judge fake): same 6 and same 2 mechanical, t6 sends none to the judge.
- 2026-11-14 dev r2 t6 (fix commit): `_Plain(used)`: a class-body AnnAssign is kept whole (type and value), so a changed field type and an annotation added to a defaulted attribute differ; a typing import goes only when no Name in the plain tree still reads it (two-pass `_plain`). New cases in test_python_gate: `a: int = 0` -> `a: str = 0` (BaseModel), bare `a: int` -> `a: str`, `a = 0` -> `a: int = 0` in a dataclass, `from typing import cast` removed with `cast()` called, `typing.cast` likewise: judged; still mechanical: argument and return annotations, an unused Optional import removed with its annotation, noqa -> ruff: ignore, import order. Changed: `a: int` -> `a: 'int'` in a class body is now judged (was mechanical). Price row `claude-haiku-5-5` 0.10/0.50/0.01/0.125 (test: 96-call token counts cost $0.1239). Mutations: old mechanical.py fails 5 new cases; row removed fails the price test. Fast suite 2346 passed. simplify skill not run (diff is small, one pass of self-review).
- 2026-11-14 qa r2 (702de1a): pass. Rechecked against D34. T3: the README records step 6 and step 16 as D34 asks, with the 6 + 2 diffs. Fake-judge replays of 6 and 16 on copies, through heavy, give the same 6 and 2 `mechanical` files (84 and 72 fake judge calls, 0 real calls). T6: 20 hostile gate probes, 19 right; 4 added as tests (702de1a). Mutations re-run: the typing-import guard removed fails 1 test, the class-scope guard removed fails 5, the price row removed fails 1. Price row checked against the published Haiku 5.5 rates. The Spent card on the stored step 6 replay shows judge ~$0.12 est. Fixed: step6-on.json said judge usd 0.0; summarise was re-run on the stored replay, giving 0.1239 (01a61ac). Full suite 2542 passed. ui-check of the run page: 390 px scrolls sideways, which predates E070 (followup). Followups: backlog/E070-followups.md (2 lines added).
- 2026-11-14 po: accepted at 702de1a (D36). T3 records step 6 and 16 as D34 ruled, t6's three false yeses are judged with tests; qa r2's TYPE_CHECKING false yes goes to E072 t6, the 390 px run page to E073 t4.
- merged at main 98fe278
