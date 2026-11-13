# E061 followups (qa, 2026-11-02)

The rest folded into E063 (po, after acceptance 1). Open:

- An unscoped tree's embed takes every missing body (`src/hrono/embed/op.py:131`, `_allowed` returns None), so another model's condensation whose body was stored but never embedded (a run stopped between condense and embed, then the condense model changed) is still embedded; filter condensation bodies of other models out of the unscoped path too.

(po 2026-11-13: folded into E068 ticket 4)
