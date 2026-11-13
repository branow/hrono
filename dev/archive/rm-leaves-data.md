# Removing a tree or a source leaves its data, and says the wrong thing

Seen on a real install (2026-11-13): a test tree over one test source was
removed with `hrono tree config rm smoke`, then the source with
`hrono sources rm smoke-oma`.

- Got: `Deleted trees/smoke.` then `tree smoke now maps EVERY source: the next
  maintain will group the whole corpus into it, over the 3 topic(s) it holds
  today`. Afterwards the db still holds the tree's 3 `nodes` rows and the
  source's 28 `sections` (with their passages and embeddings).
- Expected: removing a tree removes its topics, briefs and history, and the
  message says what went. A removed tree is never read as "maps every source".
  Removing a source drops its sections from every tree that read it, or the
  remove is refused while a tree still reads it, with the trees named.
- `rm` asks for confirmation; it should say what will be deleted (topics,
  sections) before the yes.

(po 2026-11-13: folded into E067 tickets 1-2)
