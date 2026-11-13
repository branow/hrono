# E067 followups (qa, 2026-11-13)

- The refused-source callout on the dashboard is the server's English message and tells the reader to run `hrono tree config set <t>`. In uk it stays English. Fix: build it in `_delete_note` from `Conflict.details["trees"]`, as a translated line that links to each tree's settings (src/hrono/server/ui/settings.py:870, registry/collections/sources.py:520).
- Rename refusals ("name taken", "not a name", "a job is running") show in English on the uk dashboard. Fix: map the rename's refusals to translated field errors in `item_from_the_page` (src/hrono/server/ui/settings.py:258).
- The dashboard renames a tree before it validates the rest of the form. A rename together with an invalid field (no source ticked) keeps the new name, but the other edits are refused. Fix: validate the body first, then rename (src/hrono/server/ui/settings.py:251).
- `hrono tree config rename` does not name the CLI profile's `default_tree` (config.toml) as still holding the old name. Fix: add it to `OUTSIDE`, or have the CLI check the current profile (src/hrono/registry/collections/trees.py:225, src/hrono/tree/commands.py:324).
- Removing a source leaves its condensation-text and path vectors as unreferenced cache rows. qa kept them on purpose (dc47a75), because the old rule also deleted other sources' vectors. Fix: collect the condensation texts and paths of the removed source and drop those no remaining section uses (src/hrono/registry/collections/sources.py:546).
- 2026-11-13 po: folded into E073 ticket 5.
