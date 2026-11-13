# The judge of a looked-up file sees the whole file, never the change: always material

- Cause: `src/hrono/summarize/propagate.py:144-190` `_changed_uses` sends
  the file's whole current condensation and the statement the brief took,
  not the old and new text; the prompt says the change "occurred somewhere
  within it" (`registry/collections/prompts.py:304-321`). Any material
  verdict marks the leaf stale (`propagate.py:334-338`).
- Seen: webERP t2 judged 51 topics, all material (46 only through
  `brief_uses` on shared includes); t3 44 of 44
  (`docs/evaluations/2026-11-weberp/README.md:75-84, 116-123`). The README
  promised this backlog item (`:189-191`); it was never filed.
- Expected: the judge gets the before and after of the used file (or of
  the sections the statement came from) and can say `none` when the edit
  missed what the brief took.

(po 2026-11-13: folded into E069 ticket 1)
