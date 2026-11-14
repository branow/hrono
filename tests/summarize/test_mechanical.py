"""A change in form only is `mechanical`: no call, no rewrite, no drift."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from hrono.cluster import store as cluster_store
from hrono.db import backfill
from hrono.db.database import Database
from hrono.ingest.identity import Address, content_hash
from hrono.ingest.store import insert_section, upsert_content
from hrono.summarize import briefs, lookup
from hrono.summarize import store as condense_store
from hrono.summarize.mechanical import same
from tests.summarize.test_propagate import (
    TREE,
    FakeJudge,
    _register,
    _run,
    _run_outcome,
    _upper,
)

BEFORE = '''\
import sys
import os


def run(path, retries=3):
    """Run the thing."""
    if retries > 2:
        return os.path.join(path, "x")  # join
    return sys.argv
'''

REFORMATTED = '''\
import os
import sys


def run(path, retries=3):
    """Run the thing."""
    if retries > 2:
        return os.path.join(path, "x")  # join
    return sys.argv
'''

ANNOTATED = '''\
from typing import Optional

import os
import sys


def run(path: str, retries: int = 3) -> Optional[str]:
    """Run the thing."""
    if retries > 2:
        return os.path.join(path, "x")  # join
    return sys.argv
'''

BRIEF = "Runs the thing: joins the path with x when retries are high."


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database.at(tmp_path / "hrono.db")
    with database.connect() as conn, conn:
        _register(conn)
    yield database
    database.close()


def _cut(text: str) -> list[bytes]:
    """The file as two sections, cut at a line like the splitter does."""
    lines = text.splitlines(keepends=True)
    half = len(lines) // 2
    return ["".join(lines[:half]).encode(), "".join(lines[half:]).encode()]


def _put(conn: object, path: str, text: str, version: str) -> list[int]:
    ids = []
    start = 0
    for ordinal, body in enumerate(_cut(text)):
        digest = content_hash(body)
        upsert_content(conn, digest, body)  # type: ignore[arg-type]
        condense_store.upsert(
            conn,  # type: ignore[arg-type]
            digest,
            "sonnet",
            f"condensed {path} {digest[:6]}",
            1,
            1,
        )
        ids.append(
            insert_section(
                conn,  # type: ignore[arg-type]
                source="repo",
                address=Address("git", "ex/repo", path, version),
                start=start,
                end=start + len(body),
                content_hash=digest,
                ordinal=ordinal,
            )
        )
        start += len(body)
    return ids


def _leaf(conn: object, files: dict[str, str], brief: str = BRIEF) -> int:
    """A leaf holding each file at v1 and a brief written from exactly that."""
    ids = [
        i for path, text in files.items() for i in _put(conn, path, text, "v1")
    ]
    node = cluster_store.add_leaf_node(
        conn,
        TREE,
        [(i, False, None) for i in ids],  # type: ignore[arg-type]
    )
    uris = briefs.reduce_input(conn, node, "sonnet").uris  # type: ignore[arg-type]
    briefs.upsert(
        conn,  # type: ignore[arg-type]
        node,
        brief,
        model_name="sonnet",
        prompt_name="brief",
        prompt_hash="h",
        member_signature=briefs.member_signature(conn, node),  # type: ignore[arg-type]
        input_tokens=1,
        output_tokens=1,
        members=json.dumps(list(uris)),
        source_model="sonnet",
        files=briefs.member_files(conn, node),  # type: ignore[arg-type]
    )
    return node


def _sync(conn: object, node: int, path: str, text: str, version: str) -> None:
    """What `update` does to a changed file: the old sections go, new ones
    come in under a new version and the leaf takes them."""
    old = conn.execute(  # type: ignore[attr-defined]
        "SELECT id FROM sections WHERE path = ?", (path,)
    ).fetchall()
    for row in old:
        conn.execute(  # type: ignore[attr-defined]
            "DELETE FROM node_members WHERE section_id = ?", (row["id"],)
        )
        conn.execute(  # type: ignore[attr-defined]
            "DELETE FROM sections WHERE id = ?", (row["id"],)
        )
    for section in _put(conn, path, text, version):
        cluster_store.add_member(
            conn,  # type: ignore[arg-type]
            node,
            section,
            forced=False,
            similarity=None,
        )


def _log(db: Database) -> list[tuple[str, str, str]]:
    with db.connect() as conn:
        return [
            (r["verdict"], r["action"], r["gate"])
            for r in conn.execute(
                "SELECT verdict, action, gate FROM update_log ORDER BY id"
            )
        ]


@pytest.mark.parametrize(
    "after", [REFORMATTED, ANNOTATED], ids=["imports", "types"]
)
def test_a_change_in_form_is_mechanical_with_no_call(
    db: Database, tmp_path: Path, after: str
) -> None:
    with db.connect() as conn, conn:
        leaf = _leaf(conn, {"m.py": BEFORE})
        parent = _upper(conn, 1, leaf)
        _sync(conn, leaf, "m.py", after, "v2")

    judge = FakeJudge("major")
    outcome = _run_outcome(db, judge, tmp_path)

    assert judge.calls == 0
    assert _log(db) == [("mechanical", "skipped", "ast-equal")]
    assert outcome["mechanical"] == 1 and outcome["propagated"] == 0  # type: ignore[index]
    with db.connect() as conn:
        stored = briefs.get(conn, leaf)
        assert stored["text"] == BRIEF  # the brief stays ...
        # ... and moves to the new members: nothing is owed a rewrite, and
        # the next sync compares with this version
        assert stored["member_signature"] == briefs.member_signature(conn, leaf)
        assert briefs.stale_or_missing(conn, TREE, 0, "h", "sonnet") == ()
        assert json.loads(stored["members"]) == list(
            briefs.reduce_input(conn, leaf, "sonnet").uris
        )
        assert briefs.get(conn, parent)["stale"] == 0
        drift = conn.execute("SELECT drift FROM tree_batch").fetchone()
    assert drift is None or drift["drift"] == 0


def test_a_second_sync_compares_with_the_adopted_version(
    db: Database, tmp_path: Path
) -> None:
    with db.connect() as conn, conn:
        leaf = _leaf(conn, {"m.py": BEFORE})
        _sync(conn, leaf, "m.py", REFORMATTED, "v2")
    _run(db, FakeJudge("major"), tmp_path)
    with db.connect() as conn, conn:
        _sync(conn, leaf, "m.py", ANNOTATED, "v3")

    judge = FakeJudge("major")
    _run(db, judge, tmp_path)

    assert judge.calls == 0
    assert [v for v, _a, _g in _log(db)] == ["mechanical", "mechanical"]


@pytest.mark.parametrize(
    "after",
    [
        REFORMATTED.replace("run(path,", "run(where,").replace(
            "(path,", "(where,"
        ),
        REFORMATTED.replace("retries=3", "retries=5"),
        REFORMATTED.replace("def run(path", "def run(path, extra"),
        REFORMATTED + "def broken(:\n",
    ],
    ids=["renamed-argument", "changed-default", "new-argument", "unparsable"],
)
def test_a_real_change_goes_to_the_judge(
    db: Database, tmp_path: Path, after: str
) -> None:
    with db.connect() as conn, conn:
        leaf = _leaf(conn, {"m.py": BEFORE})
        _sync(conn, leaf, "m.py", after, "v2")

    judge = FakeJudge("minor")
    _run(db, judge, tmp_path)

    assert judge.calls > 0
    assert _log(db) == [("minor", "propagated", "judge")]
    with db.connect() as conn:
        # a judged leaf still owes its rewrite, as before
        assert briefs.stale_or_missing(conn, TREE, 0, "h", "sonnet") == (leaf,)


def test_a_docstring_the_brief_quotes_is_judged(
    db: Database, tmp_path: Path
) -> None:
    spaced = REFORMATTED.replace(
        '"""Run the thing."""', '"""Run  the\n    thing."""'
    )
    with db.connect() as conn, conn:
        leaf = _leaf(
            conn, {"m.py": BEFORE}, brief="It says: Run the thing. Then more."
        )
        _sync(conn, leaf, "m.py", spaced, "v2")
    judge = FakeJudge("none")
    _run(db, judge, tmp_path)
    assert judge.calls > 0 and _log(db) == [("none", "skipped", "judge")]


def test_the_same_docstring_change_is_mechanical_when_not_quoted(
    db: Database, tmp_path: Path
) -> None:
    spaced = REFORMATTED.replace(
        '"""Run the thing."""', '"""Run  the\n    thing."""'
    )
    with db.connect() as conn, conn:
        leaf = _leaf(conn, {"m.py": BEFORE})
        _sync(conn, leaf, "m.py", spaced, "v2")
    judge = FakeJudge("none")
    _run(db, judge, tmp_path)
    assert judge.calls == 0 and _log(db)[0][0] == "mechanical"


def test_the_judge_reads_only_the_files_that_really_changed(
    db: Database, tmp_path: Path
) -> None:
    with db.connect() as conn, conn:
        leaf = _leaf(
            conn, {"m.py": BEFORE, "n.py": "A = 1\nB = 2\nC = 3\nD = 4\n"}
        )
        _sync(conn, leaf, "m.py", ANNOTATED, "v2")
        _sync(conn, leaf, "n.py", "A = 1\nB = 2\nC = 3\nD = 5\n", "v2")

    judge = FakeJudge("none")
    _run(db, judge, tmp_path)

    shown = judge.requests[0].content
    assert "=== n.py ===" in shown and "=== m.py ===" not in shown


def test_the_judge_may_answer_mechanical(db: Database, tmp_path: Path) -> None:
    # a file the gate cannot prove (it does not parse as Python) but the judge
    # reads as layout only: the same effect as the gate's verdict
    with db.connect() as conn, conn:
        leaf = _leaf(conn, {"m.py": BEFORE + "def broken(:\n"})
        parent = _upper(conn, 1, leaf)
        _sync(conn, leaf, "m.py", BEFORE + "def broken(:\n\n\n", "v2")

    judge = FakeJudge("mechanical")
    _run(db, judge, tmp_path)

    assert judge.calls == 2
    assert _log(db) == [("mechanical", "skipped", "judge")]
    with db.connect() as conn:
        assert briefs.stale_or_missing(conn, TREE, 0, "h", "sonnet") == ()
        assert briefs.get(conn, leaf)["text"] == BRIEF
        assert briefs.get(conn, parent)["stale"] == 0


def test_a_section_that_moved_in_makes_the_judge_read_the_leaf(
    db: Database, tmp_path: Path
) -> None:
    # the reformatted file would pass, but the leaf also took the second
    # section of a file it held only the first of: the gate cannot say that
    # is nothing
    with db.connect() as conn, conn:
        leaf = _leaf(
            conn, {"m.py": BEFORE, "n.py": "A = 1\nB = 2\nC = 3\nD = 4\n"}
        )
        second = conn.execute(
            "SELECT id FROM sections WHERE path = 'n.py' AND ordinal = 1"
        ).fetchone()["id"]
        conn.execute("DELETE FROM node_members WHERE section_id = ?", (second,))
        conn.execute(
            "UPDATE briefs SET member_signature = ?, files = ? "
            "WHERE node_id = ?",
            (
                briefs.member_signature(conn, leaf),
                briefs.member_files(conn, leaf),
                leaf,
            ),
        )
        cluster_store.add_member(
            conn, leaf, second, forced=False, similarity=None
        )
        _sync(conn, leaf, "m.py", REFORMATTED, "v2")

    judge = FakeJudge("none")
    _run(db, judge, tmp_path)

    assert judge.calls > 0
    assert _log(db) == [("none", "skipped", "judge")]


def test_a_brief_from_before_files_were_kept_is_judged(
    db: Database, tmp_path: Path
) -> None:
    with db.connect() as conn, conn:
        leaf = _leaf(conn, {"m.py": BEFORE})
        conn.execute(
            "UPDATE briefs SET files = '{}' WHERE node_id = ?", (leaf,)
        )
        _sync(conn, leaf, "m.py", REFORMATTED, "v2")
    judge = FakeJudge("none")
    _run(db, judge, tmp_path)
    assert judge.calls > 0 and _log(db) == [("none", "skipped", "judge")]


def test_a_looked_up_file_changed_in_form_is_mechanical(
    db: Database, tmp_path: Path
) -> None:
    with db.connect() as conn, conn:
        leaf = _leaf(conn, {"n.py": "A = 1\n"})
        _put(conn, "m.py", BEFORE, "v1")
        lookup.store_uses(conn, leaf, [lookup.Use("repo/m.py", "joins x")])
        conn.execute("DELETE FROM sections WHERE path = 'm.py'")
        _put(conn, "m.py", ANNOTATED, "v2")

    judge = FakeJudge("major")
    _run(db, judge, tmp_path)

    assert judge.calls == 0
    assert _log(db) == [("mechanical", "skipped", "ast-equal")]
    with db.connect() as conn:
        assert not lookup.changed_uses(conn, leaf)  # judged at this version
        assert briefs.get(conn, leaf)["stale"] == 0


def test_the_brief_stage_keeps_what_it_was_written_from(db: Database) -> None:
    with db.connect() as conn, conn:
        leaf = _leaf(conn, {"m.py": BEFORE})
        before = briefs.get(conn, leaf)["files"]
        briefs.upsert(  # a hand edit or an insights pass leaves the members
            conn,
            leaf,
            "edited",
            model_name="sonnet",
            prompt_name="brief",
            prompt_hash="h",
            member_signature="s",
            input_tokens=1,
            output_tokens=1,
        )
        after = briefs.get(conn, leaf)["files"]
    assert json.loads(before) and after == before


def test_the_upgrade_records_files_for_a_brief_that_still_matches(
    db: Database,
) -> None:
    with db.connect() as conn, conn:
        fresh = _leaf(conn, {"m.py": BEFORE})
        old = _leaf(conn, {"n.py": "A = 1\n"})
        conn.execute("UPDATE briefs SET files = '{}'")
        conn.execute(
            "UPDATE briefs SET member_signature = 'moved' WHERE node_id = ?",
            (old,),
        )
        backfill.brief_files(conn)
        assert json.loads(briefs.get(conn, fresh)["files"])
        assert briefs.get(conn, old)["files"] == "{}"
        assert backfill.STEPS[57] is backfill.brief_files


# -- the gate on its own -----------------------------------------------------


@pytest.mark.parametrize(
    ("before", "after", "brief", "expect"),
    [
        ("x = 1\n", "x  =  1  # new note\n", "", True),
        (
            "x = 1\n",
            "x = 1  # now retries 3 times\n",
            "it now retries 3 times",
            False,
        ),
        ("import b\nimport a\n", "import a\nimport b\n", "", True),
        ("import a\n", "import a\nimport b\n", "", False),
        ("x: int = 1\n", "x = 1\n", "", True),
        (
            "def f(a):\n    pass\n",
            "def f(a: int) -> None:\n    pass\n",
            "",
            True,
        ),
        ("f(1, 2)\n", "f(2, 1)\n", "", False),
        ("s = 'a  b'\n", "s = 'a b'\n", "", False),  # a string is not layout
        ("x = (\n", "x = 1\n", "", False),  # does not parse
        ("", "\n", "", True),  # an empty module (__init__.py) is still a tree
        ("", "# header\n", "", True),
        ("", "x = 1\n", "", False),
        # a bare declaration in a class body is a field (dataclass, model,
        # NamedTuple): adding or removing one is not a typing change
        (
            "class C:\n    a: int\n",
            "class C:\n    a: int\n    b: str\n",
            "",
            False,
        ),
        (
            "class C:\n    a: int\n    b: str\n",
            "class C:\n    a: int\n",
            "",
            False,
        ),
        # what a class accepts is its field types: a changed or added
        # annotation in a class body is judged, never mechanical
        (
            "class C(BaseModel):\n    a: int = 0\n",
            "class C(BaseModel):\n    a: str = 0\n",
            "",
            False,
        ),
        (
            "class C:\n    a: int\n",
            "class C:\n    a: str\n",
            "",
            False,
        ),
        (
            "@dataclass\nclass C:\n    a = 0\n",
            "@dataclass\nclass C:\n    a: int = 0\n",
            "",
            False,
        ),
        # a typing import goes only when nothing still names it
        (
            "from typing import cast\n\nx = cast(int, y)\n",
            "x = cast(int, y)\n",
            "",
            False,
        ),
        (
            "import typing\n\nx = typing.cast(int, y)\n",
            "x = typing.cast(int, y)\n",
            "",
            False,
        ),
        (
            "from typing import Optional\n\ndef f(a: Optional[int]): pass\n",
            "def f(a): pass\n",
            "",
            True,
        ),
        # an annotation Python evaluates at import still needs its import
        (
            "from typing import Optional\n\ndef f(x: Optional[int]): pass\n",
            "def f(x: Optional[int]): pass\n",
            "",
            False,
        ),
        (
            "from typing import Final\n\nX: Final = 1\n",
            "X: Final = 1\n",
            "",
            False,
        ),
        (
            "import typing\n\ndef f() -> typing.Optional[int]: pass\n",
            "def f() -> typing.Optional[int]: pass\n",
            "",
            False,
        ),
        (
            "from __future__ import annotations\nfrom typing import Optional"
            "\n\ndef f(x: Optional[int]): pass\n",
            "from __future__ import annotations\n\n"
            "def f(x: Optional[int]): pass\n",
            "",
            True,  # a string at runtime: nothing is looked up
        ),
        # the names an `if` test reads are in use: the block is dropped from
        # the normal form, the import it needs is not
        (
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            "    import x\n",
            "if TYPE_CHECKING:\n    import x\n",
            "",
            False,
        ),
        (
            "import typing\n\nif typing.TYPE_CHECKING:\n    import x\n",
            "if typing.TYPE_CHECKING:\n    import x\n",
            "",
            False,
        ),
        (
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            "    import x\n",
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n"
            "    import y\n",
            "",
            True,  # both still bind it; the block is typing only
        ),
        (
            "def f(a):\n    return a\n",
            "def f(a: int, b: str = 'x') -> int:\n    return a\n",
            "",
            False,  # b is a new argument
        ),
        (
            "def f(a):\n    return a\n",
            "def f(a: int) -> int:\n    return a\n",
            "",
            True,
        ),
        (
            "x = f()  # noqa: F403\n",
            "x = f()  # ruff: ignore[undefined-local-with-import-star]\n",
            "",
            True,
        ),
        (
            "from typing import cast\nimport b\nimport a\n",
            "import a\nimport b\nfrom typing import cast\n",
            "",
            True,
        ),
        # qa r2 probes: aliases, nesting and scopes of the class-body rule
        (
            "from typing import cast as c\n\nx = c(int, y)\n",
            "x = c(int, y)\n",
            "",
            False,
        ),
        (
            "def f():\n    class A(BaseModel):\n        a: int = 0\n",
            "def f():\n    class A(BaseModel):\n        a: str = 0\n",
            "",
            False,
        ),
        (
            "@dataclass\nclass A:\n    a: ClassVar[int] = 0\n",
            "@dataclass\nclass A:\n    a: int = 0\n",
            "",
            False,  # a class variable becomes a field
        ),
        (
            "class A:\n    def f(self, a):\n        x = a\n        return x\n",
            "class A:\n    def f(self, a: int) -> int:\n"
            "        x: int = a\n        return x\n",
            "",
            True,  # a method's annotations are not fields
        ),
    ],
)
def test_python_gate(before: str, after: str, brief: str, expect: bool) -> None:
    assert same("m.py", before, after, brief) is expect


@pytest.mark.parametrize(
    ("before", "after", "expect"),
    [
        (
            "function f(a){return a+1}\n",
            "function f(a) {\n  return a + 1;\n}\n",
            False,
        ),
        (
            "function f(a) { return a + 1; }\n",
            "function f(a) {\n  return a + 1;\n}\n",
            True,
        ),
        ("var a = 1; // old\n", "var a = 1;\n", True),
        ("var a = 1;\n", "var a = 2;\n", False),
        ("var a = ;\n", "var a = 1;\n", False),  # does not parse
    ],
)
def test_other_code_gate(before: str, after: str, expect: bool) -> None:
    assert same("m.js", before, after, "") is expect


def test_prose_and_data_never_pass() -> None:
    assert not same("README.md", "a b\n", "a  b\n", "")
    assert not same("c.yaml", "a: 1\n", "a:  1\n", "")
