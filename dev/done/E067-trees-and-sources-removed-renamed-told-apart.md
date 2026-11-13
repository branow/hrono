---
id: E067
title: an admin removes, renames and tells apart trees and sources
priority: medium
kinds: [ui, backend]
depends_on: []
outcomes: [O6, O7]
journeys: [J3, J7]
waits_on: []
---

## Goal
An admin who made a test tree beside the real one (a real install,
2026-11-13) cannot clean up or rename without editing the database:
`hrono tree config rm smoke` left 3 `nodes` rows and printed "tree smoke now
maps EVERY source"; `hrono sources rm smoke-oma` left 28 sections with
their passages and embeddings; a tree's evaluation name sticks forever; and
the Sources table shows no tree, so two sources over one repository look
like a duplicate. Last in the run's order (D23): no other epic depends on it.

## Build on
- Delete preview: Settings already "shows what a delete would leave stale
  before you confirm it" (docs/dashboard.md, Settings;
  `src/hrono/registry/impact.py`); the CLI `rm` confirm
  (`registry/commands.py:173`) prints the same preview.
- The "maps EVERY source" line (`registry/collections/trees.py:153`) is the
  unscoped-tree warning; never print it for a removed tree.
- Rename: the name lives in `registry.name`, the tree's `config.name` and
  the `tree` column of `nodes`, `section_coords`, `jobs`, `tree_batch`,
  `update_log`, `misfit`, `recall_log`, `tree_health` (grep the schema for
  any other); one SQLite transaction, no model call. Outside the server:
  `~/.hrono/agent.json` and export folders are named, not changed.
- Sources page = Settings > sources (`server/ui/settings.py`, `config.html`);
  the tree picker already scopes other pages.
- Rulings: D25 (what `rm` of a source does), D26 (rename keeps exports).
- Backlog: `archive/rm-leaves-data.md`, `archive/tree-rename.md`,
  `archive/E067-sources-show-their-trees.md`, `archive/E065-followups.md`.

## Design
- Sources table gains a "Trees" column: tree names as links to that tree's
  settings; "no tree reads this source" in muted text when none; an
  unscoped tree shows as "all trees: <name>" on every row.
- Filter above the table: "Show sources of <tree picker's tree>" by default,
  with a "Show all sources" link; the state is in the URL (`?tree=`).
- Same location: a small "same location as <other source>" note under the
  location cell, both rows.
- Rename: a "Rename" field on the tree's edit form; on save the page says
  "Renamed <old> to <new>. Still named <old> outside the server: <list>".
  Refusals as field errors: "name taken", "a job is running on this tree".
- Remove confirm (CLI and dashboard): "Deletes tree <t>: N topics, M
  briefs, K runs of history." / "Deletes source <s>: N sections from trees
  <a, b>." Then the yes.
- 390 and 1440, light and dark, en and uk, keyboard reachable.

## Tickets

### 1 removing a tree removes its data and says what went
Done when:
- [ ] on the flask copy with a second tree `smoke` over a second source,
      `hrono tree config rm smoke` prints what it will delete before the
      yes, then removes its rows from every table above (counts per table
      before and after in the Log) and never prints "maps EVERY source"

### 2 removing a source drops its sections or is refused naming the trees
Done when:
- [ ] `hrono sources rm` of a source a scoped tree names is refused with
      that tree named; once no scoped tree names it, the remove deletes its
      sections, passages and embeddings (counts before and after) and the
      topics that held them are repaired on the next sync
- [ ] the dashboard delete shows the same preview and outcome

### 3 a tree can be renamed from the CLI, the API and the dashboard
Done when:
- [ ] `hrono tree config rename smoke trial` renames in one transaction:
      history (Runs, activity, recall log, Health) shows under `trial`, the
      next sync makes zero calls, and the output names `agent.json` and
      export folders still saying `smoke`
- [ ] a taken name and a running job are refused with the reason (CLI,
      API, dashboard each tested)

### 4 the Sources page says which trees read each source
Done when:
- [ ] screenshots of Sources (filtered and all) and the rename form at 390
      and 1440, light and dark; two sources over one location are marked

### 5 POST /jobs refuses a tree-scoped op on an unregistered tree (E065)
Done when:
- [ ] every tree-scoped op (brief, brief-upper, ...) on an unknown tree
      gets the same 404 as settle (test per op, `server/jobs.py:115`)

## Out of scope
- Moving a source between trees; renaming a source.

## Tried

## Log
- 2026-11-13 po: created from O6, O7 and four backlog files.
- 2026-11-13 dev: round 1 started, tickets 1-3 (worktree .claude/worktrees/E067).
- 2026-11-13 dev round 1 part 1 (tickets 1-3, commits e52d069 372ba32 2d780f1; the first holds the registry core, rename core and every API test, so tickets are not cleanly one commit each). Real app = bench copy at .claude/worktrees/E067/.hrono, CLI against it. T3: `tree config rename requests smoke` then `smoke trial`: nodes 10 / section_coords 170 / recall_log 64 / briefs 10 / jobs 1 (a noop job added) moved to the new name, old name 0 in every table; rename onto `flask` refused "name taken", exit 1. T1: `tree config rm trial` printed "Deletes tree trial: 10 topics, 10 briefs, 1 run of history." before the yes; n aborted; y: jobs 1->0, nodes 10->0, section_coords 170->0, recall_log 64->0, briefs 10->0; whole db nodes 83->73, briefs 83->73, section_coords 1319->1149, brief passages 90->80; never "maps EVERY source". T2: `sources rm streamlink` refused naming tree streamlink; `sources rm requests` (no tree names it): before sections 170 passages 1158 fts 1158 embeddings 13397 contents 13397 condensations 1312, after 0 0 0 11013 11013 1142; repair on next sync proven by tests/tree/test_sync_chain.py (a sync retires the emptied topics; no live sync, it bills). Dashboard on the copy: delete preview "Deletes tree flask: 19 topics, 19 briefs, 0 runs of history.", source refused page without button, Name field rename st<->streamlink with the flash; all survived a server restart. ui-check on the 3 pages: 12 views, 0 problems. Mutations (each failed a test): skip a table in tree delete; rename without config name; no running-job refusal on rename and on rm; no taken-name refusal; no scoped-tree refusal on source rm; no fts clear; no unused-content filter; rename branch off in the dashboard; refused-page button; CLI dry run. Not done: ui toolkit steps 1-2 (craft, clarify, harden skills) for the new copy; ticket 4 owns the Sources page and screenshots. Fast suite: 2236 pass, 1 fail already red on main (tests/server/test_ui_setup.py cannot_be_reached; backlog file written).
- 2026-11-13 dev round 1 part 2 (tickets 4-5, commits cd1b433 1a28afa + refactor). T5: every op with a tree is refused 404 in POST /jobs (test per op, parametrized over OPS in tests/server/test_trees.py) and in the dashboard sync, export, recheck, run and prompt-preview doors (tests/server/test_ui_jobs.py); mutations: guard removed in each of the 5 places, each failed a test. T4: Sources table Trees column, `?all=1` filter, same-location note; bench copy with a twin source (same url), an orphan and a long name, served on a real port, ui-check 16 en + 8 uk views, 0 problems after wrapping long names in the table and tree-form picker (it found a 425px sideways scroll); screenshots in dev/evidence/E067/ui4 (1280 and 390, light and dark, en and uk; ui-check has no 1440). Server restarted, page unchanged (rendered from the registry). Mutations: filter off, same-location filter inverted, no-reader label off: each failed a test. Fast suite 2265 pass, 1 fail already red on main (test_ui_setup cannot_be_reached). simplify ran single-pass (no Agent tool): one dedup. Not run: impeccable craft/clarify/harden skills.

- 2026-11-13 qa round 1: pass at dc47a75. Bench copy served on a real port. CLI: renamed requests to smoke; per-table counts moved, old name at 0 everywhere. `tree config rm smoke`: preview before the yes, n aborts, y empties jobs/nodes/section_coords/recall_log/briefs, no 'EVERY'. `sources rm streamlink` refused naming the tree. `sources rm requests`: sections 170 to 0, passages 1158 to 0, fts 1158 to 0, embeddings 13397 to 11013. Next sync after the rename: the same 4 brief calls on topic 20 as an unrenamed copy (the bench trees are already stale for today's code; connection pointed at a dead endpoint, no billing), so the rename added no call. Dashboard: tree and source delete previews and outcomes, refused source without a button, uk; rename via the Name field, then a taken name and 'two words'. Hostile API input: empty, 5000 chars, unicode, same name, no token; POST /jobs on an unknown tree for brief, brief-upper and embed is a 404. ui-check: en 36 and uk 20 views, 0 problems; critique in dev/evidence/E067/critique.md. Re-ran mutations: rm busy-job guard off, and the dashboard run-door guard off; each failed a test. Fixed: eff5a8d (the dashboard rename skipped name validation, and a revert after a rename brought rows back under the old name), dc47a75 (a source rm deleted other sources' condensation vectors: 1184 on the streamlink step-18 copy). Full suite 2454 pass, 1 fail also red on main (test-ui-setup-unreachable-source-fails-on-main.md). Followups: dev/backlog/E067-followups.md.
- 2026-11-13 po: accepted at dc47a75. Remove, rename and the Sources Trees column work on the bench copy (qa counts per table; screenshots en/uk 1280 and 390 seen). The uk refusal copy, rename-before-validate, default_tree naming and the leftover vector rows are minor and folded into E073 ticket 5; 1440 shots replaced by 1280 (ui-check has no 1440).
- merged at main ad8bad0
