# E070 followups (qa round 1)

- Gate passes a changed field type in a class body (`a: int = 0` -> `a: str = 0` in a pydantic model or dataclass), which changes validation; `src/hrono/summarize/mechanical.py:147` (visit_AnnAssign); keep class-body annotations when the class has a base or decorator, or send them to the judge.
- Gate passes removing `from typing import cast` while `cast(...)` is still called (NameError at import); `src/hrono/summarize/mechanical.py:172` (visit_ImportFrom); drop a typing import only when none of its names is still used.
