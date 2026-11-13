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
