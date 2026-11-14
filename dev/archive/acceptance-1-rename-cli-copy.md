# Rename from the CLI: a regex for a bad name, a fixed path for the leftovers

Found by acceptance pass 1 (2026-11-14), early pass on ef3498f.

**What the user did.** On the flask copy:
`hrono tree config rename smoke 'bad name!'` and
`hrono tree config rename requests req2`, with `HRONO_HOME` set to another
folder and no `agent.json` anywhere.

**What happened.**
- The bad name prints `invalid request` / `body.name: String should match
  pattern '^[^\s/]+$'`: a pydantic regex, not words.
- The good rename prints "Still named requests outside the server: project
  entries in ~/.hrono/agent.json; export folders made under the old name."
  The path is the default, not this profile's home, and it is said whether
  or not that file names the tree.

**What they expected.** "A tree name has no spaces or slashes" (the words
the dashboard's field error will use, E073 t5); the leftovers line naming
the real `agent.json` path, and only when it holds the old name.

**Where it comes from.** The CLI prints the server's validation details
raw (`client/http.py` error formatting); the rename hint is fixed text in
`registry/collections/trees.py` / the CLI rename command.
