"""The per-collection descriptor the registry engine is driven by.

Each config collection (sources, connections, models, prompts) is one
``Descriptor`` (data); the engine walks it to build a uniform CRUD surface, so a
new collection is a descriptor, never a new branch in the engine.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, BaseModel, StringConstraints
from pydantic_core import PydanticCustomError

from hrono.crypto.cipher import Cipher
from hrono.db.database import Database
from hrono.errors import BadRequest


class ValidationFailed(BadRequest):
    """A write was rejected by a collection's validation hook (maps to 400)."""

    def __init__(
        self, reason: str, *, details: dict[str, object] | None = None
    ) -> None:
        super().__init__(reason, details=details)
        self.reason = reason


# Every collection is keyed by this and addressed by it in a URL, so the same
# three rules apply to all of them: it must exist, it must not be whitespace
# pretending to exist, and it must not carry a separator that would change
# which route it lands on. Declared once — five models with `name: str` let an
# EMPTY name into the trees list, where it rendered as a switcher entry nobody
# could select or delete.
def _plain_name(name: str) -> str:
    """Words for the refusal, not pydantic's pattern text."""
    if not name or any(c.isspace() or c == "/" for c in name):
        raise PydanticCustomError(
            "registry_name", "A name has no spaces or slashes"
        )
    return name


RegistryName = Annotated[
    str,
    # No `min_length`: the check above already refuses an empty name, so a
    # minimum could not fail on its own -- a constraint nobody can break is a
    # constraint nobody is checking.
    StringConstraints(max_length=200, strip_whitespace=True),
    AfterValidator(_plain_name),
]


@dataclass(frozen=True)
class ValidationContext:
    """What a validation hook may need beyond the config it is validating.

    A hook can read a sibling collection (e.g. resolve a referenced connection)
    through ``database`` and decrypt that row's secret with ``cipher``.
    ``cache_root`` anchors where a subprocess LLM backend may run; None
    when the server has no database file to anchor one on.
    """

    database: Database
    cipher: Cipher
    cache_root: Path | None = None


@dataclass(frozen=True)
class Removal:
    """What deleting one item takes with it, counted before it is done.

    The CLI and the API say it in English (`text`); the dashboard builds the
    same sentence from the fields in the reader's language.
    """

    kind: str  # "tree" or "source"
    name: str
    topics: int = 0
    briefs: int = 0
    runs: int = 0
    sections: int = 0
    trees: tuple[str, ...] = ()

    def text(self) -> str:
        if self.kind == "tree":
            what = (
                f"{_count(self.topics, 'topic')}, "
                f"{_count(self.briefs, 'brief')}, "
                f"{_count(self.runs, 'run')} of history"
            )
        else:
            what = _count(self.sections, "section")
            if self.trees:
                what += " from trees " + ", ".join(self.trees)
        return f"{self.kind} {self.name}: {what}"


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


@dataclass(frozen=True)
class Descriptor:
    collection: str
    model: type[BaseModel]
    secret_paths: tuple[tuple[str, ...], ...]
    write_role: str
    validate: Callable[[dict[str, object], ValidationContext], None] | None = (
        None
    )
    # Asked before a row is removed. It may RAISE to refuse, and it may
    # return a note for the response — deleting one small config row can arm a
    # very large operation, and the operator has to hear about it at the moment
    # they do it, not at the moment it happens. `validate` covers writes only,
    # and "may this be deleted" is a different question that more than one
    # collection will eventually have. A seeded default RESETS rather than
    # deletes and returns before this is reached, which is correct — a reset is
    # not a delete — but the first collection to want both will have to say
    # which it means.
    before_delete: Callable[[str, ValidationContext], Removal | None] | None = (
        None
    )
    # Runs in the delete's own write transaction, just before the row goes:
    # takes with it the data the row owned (a tree's topics, a source's
    # sections), so the row and its data go together or not at all.
    on_delete: Callable[[sqlite3.Connection, str], None] | None = None
    defaults: tuple[dict[str, object], ...] = ()
    # default name -> content hashes of earlier shipped versions of it. A row
    # still holding one was never edited, so a start replaces it with the
    # current default; any other content is the user's and is left alone.
    superseded: dict[str, tuple[str, ...]] = field(default_factory=dict)
