# E070 followups (qa round 1)

- Gate passes a changed field type in a class body (`a: int = 0` -> `a: str = 0` in a pydantic model or dataclass), which changes validation; `src/hrono/summarize/mechanical.py:147` (visit_AnnAssign); keep class-body annotations when the class has a base or decorator, or send them to the judge.
- Gate passes removing `from typing import cast` while `cast(...)` is still called (NameError at import); `src/hrono/summarize/mechanical.py:172` (visit_ImportFrom); drop a typing import only when none of its names is still used.
- Gate passes an annotation added to a defaulted class attribute (`a = 0` -> `a: int = 0` in a dataclass adds a field to its constructor); `src/hrono/summarize/mechanical.py:142` (visit_ClassDef keeps only bare declarations); in a class body keep "annotated with a value" distinct from a plain assign, dropping only the type.
- `claude-haiku-5-5` (what `haiku` resolves to on claude-code today) has no row in `src/hrono/usage/prices.py:60`, so replay.py's judge cost and the run page's Spent card read $0 / "unknown" (qa r1 step 6 real judge: 96 calls, 192 in, 74828 out, 817062 cache read, 626102 cache write tokens, about $0.12 at $0.10/$0.50 per MTok); add the row.

All four folded into E070 t6 (D34, 2026-11-14).

# E070 followups (qa round 2)

- Gate passes removing `from typing import TYPE_CHECKING` while an `if TYPE_CHECKING:` block stays (NameError at import): `_Plain.visit_If` drops the block before `_plain` collects the names in use; `src/hrono/summarize/mechanical.py:183`; when a kept file has a `TYPE_CHECKING` test, require the names in that test to be bound (import or assign), else go to the judge.
- Run page at 390 px scrolls sideways (page 498 px): the Stage table's Cost column ("unknown no price for sonnet", 409 px) and the Changes diff lines (490 px) do not wrap; `src/hrono/server/templates/` job page; wrap the cost note under the value and let diff lines scroll inside their own box. Not from E070.

Round 2: the TYPE_CHECKING line folded into E072 t6, the run page line into E073 t4 (D36, 2026-11-14).
