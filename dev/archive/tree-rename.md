# A tree can be renamed

A tree's name is fixed once it is built. A tree first made for an evaluation
and then kept for daily use keeps its evaluation name, because there is no
rename in the CLI, the API or the dashboard. Doing it by hand means stopping the
server and editing every table that holds the name.

Seen on a real install (2026-11-13): the name is stored in `registry.name` and
the tree's `config.name`, and in the `tree` column of `nodes`,
`section_coords`, `jobs`, `tree_batch`, `update_log`, `misfit`, `recall_log`
and `tree_health`. Outside the db, `~/.hrono/agent.json` and each export folder
name the tree too.

- `hrono tree config rename <old> <new>` (and the API route and the dashboard's
  edit form) renames a tree in one transaction, with no model call and nothing
  stale.
- The tree's history (jobs, activity, recall log, health) follows the new name.
- A name already taken, or a job running on the tree, is refused with the
  reason.
- The output says what still names the old tree outside the server (the
  agent settings, exports), so the user can update it.

(po 2026-11-13: folded into E067 ticket 3)
