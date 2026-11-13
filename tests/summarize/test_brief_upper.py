import hashlib
import json
from collections.abc import Iterator

import pytest

from hrono.cluster import store as cluster_store
from hrono.db.backfill import upper_signature_over_files
from hrono.db.database import Database
from hrono.jobs.model import Job
from hrono.jobs.ops import JobContext
from hrono.llm.client import (
    CompletionRequest,
    CompletionResult,
    Interrupted,
    LLMError,
    Usage,
)
from hrono.registry import store as registry_store
from hrono.summarize import briefs
from hrono.summarize.brief_upper import brief_upper
from tests.export.test_render import add_section
from tests.summarize.concurrent_client import Paired
from tests.summarize.test_shape import ECHOED, _default

MODEL = "sonnet"
TEMPLATE = "Abstract across children: {content}"
TREE = "default"


class FakeCompletion:
    def __init__(self, fail_on: int | None = None) -> None:
        self.calls = 0
        self.contents: list[str] = []
        self._fail_on = fail_on

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.calls += 1
        self.contents.append(request.content)
        if self._fail_on == self.calls:
            raise LLMError("call failed")
        return CompletionResult(
            "This branch gathers the signing and serialization modules.",
            Usage(50, 20),
        )


class Timeout(FakeCompletion):
    """A call that is cut off (timed out) on its ``on``-th request."""

    def __init__(self, on: int) -> None:
        super().__init__()
        self._on = on

    def complete(self, request: CompletionRequest) -> CompletionResult:
        if self.calls + 1 == self._on:
            self.calls += 1
            raise Interrupted("claude-code call timed out")
        return super().complete(request)


def register(conn: object) -> None:
    registry_store.insert(
        conn,  # type: ignore[arg-type]
        "models",
        MODEL,
        json.dumps(
            {
                "name": MODEL,
                "kind": "text",
                "connection": "anthropic",
                "model": "claude-sonnet-5",
                "params": {},
            }
        ),
        None,
        "t",
    )
    registry_store.insert(
        conn,  # type: ignore[arg-type]
        "prompts",
        "brief-upper",
        json.dumps(
            {"name": "brief-upper", "role": "brief-upper", "template": TEMPLATE}
        ),
        None,
        "t",
    )


def leaf_node(conn: object, label: int, text: str) -> int:
    cursor = conn.execute(  # type: ignore[attr-defined]
        "INSERT INTO nodes(tree, level, label, created_at) "
        "VALUES ('default', 0, ?, 't')",
        (label,),
    )
    node_id = int(cursor.lastrowid)
    briefs.upsert(
        conn,  # type: ignore[arg-type]
        node_id,
        text,
        model_name=MODEL,
        prompt_name="brief",
        prompt_hash="h",
        member_signature="sig",
        input_tokens=1,
        output_tokens=1,
    )
    return node_id


def job(level: int = 1) -> Job:
    return Job(
        id="bu1",
        parent_id=None,
        tree=TREE,
        op="brief-upper",
        scope={"level": level},
        status="running",
        error=None,
        created_at="t",
        updated_at="t",
    )


@pytest.fixture
def db(tmp_path: object) -> Iterator[tuple[Database, list[int]]]:
    database = Database.at(tmp_path / "hrono.db")
    with database.connect() as conn, conn:
        register(conn)
        a = leaf_node(conn, 0, "child brief A about widgets")
        b = leaf_node(conn, 0, "child brief B about gadgets")
        c = leaf_node(
            conn,
            1,
            "child brief C about pipelines\n\n## Hazards\n- lost on restart",
        )
        d = leaf_node(conn, 1, "child brief D about queues")
        # two level-1 parents: {a,b} and {c,d}
        cluster_store.replace_level(
            conn,
            TREE,
            1,
            [
                (0, a, False, None),
                (0, b, False, None),
                (1, c, False, None),
                (1, d, False, None),
            ],
        )
    yield database, [a, b, c, d]
    database.close()


def _parents(db: Database) -> list[int]:
    with db.connect() as conn:
        return [
            int(r["id"])
            for r in conn.execute(
                "SELECT id FROM nodes WHERE level = 1 ORDER BY id"
            ).fetchall()
        ]


def test_writes_a_parent_brief_from_child_briefs(
    db: Database,
) -> None:
    database, _ = db
    client = FakeCompletion()
    brief_upper(job(), JobContext(database), client=client)
    assert client.calls == 2  # one per level-1 parent
    with database.connect() as conn:
        for parent in _parents(database):
            row = briefs.get(conn, parent)
            assert row is not None
            assert row["model_name"] == MODEL
            assert row["prompt_name"] == "brief-upper"
            assert row["input_tokens"] == 50


def test_input_is_the_child_briefs_not_sections(db: Database) -> None:
    database, _ = db
    client = FakeCompletion()
    brief_upper(job(), JobContext(database), client=client)
    joined = "\n".join(client.contents)
    assert "Abstract across children:" in joined
    assert "child brief A about widgets" in joined
    assert "{content}" not in joined


def test_child_references_are_recorded_beside_the_text(db: Database) -> None:
    # the raw "Children:" list must not live in the brief text, because
    # recall would index it and render already shows it as titled links.
    database, _ = db
    brief_upper(job(), JobContext(database), client=FakeCompletion())
    parents = _parents(database)
    with database.connect() as conn:
        row = briefs.get(conn, parents[0])
        assert row is not None
        assert "Children:" not in row["text"]
        children = briefs.child_ids(conn, parents[0])
        assert json.loads(row["members"]) == [f"node {c}" for c in children]
        for child in children:
            assert f"node {child}" not in row["text"]


def test_rerun_makes_zero_calls(db: Database) -> None:
    database, _ = db
    brief_upper(job(), JobContext(database), client=FakeCompletion())
    second = FakeCompletion()
    brief_upper(job(), JobContext(database), client=second)
    assert second.calls == 0


def test_failing_parent_keeps_earlier_progress(db: Database) -> None:
    database, _ = db
    with pytest.raises(LLMError):
        brief_upper(
            job(), JobContext(database), client=FakeCompletion(fail_on=2)
        )
    with database.connect() as conn:
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM briefs WHERE node_id IN "
                "(SELECT id FROM nodes WHERE level=1)"
            ).fetchone()[0]
            == 1
        )
    resumed = FakeCompletion()
    brief_upper(job(), JobContext(database), client=resumed)
    assert resumed.calls == 1


def test_the_run_reports_the_tokens_it_spent(db: Database) -> None:
    database, _ = db
    outcome = brief_upper(job(), JobContext(database), client=FakeCompletion())

    assert isinstance(outcome["tokens"], dict)
    assert outcome["tokens"]["input"] > 0  # type: ignore[index]


def test_the_upper_nodes_are_briefed_concurrently(
    db: tuple[Database, list[int]],
) -> None:
    # the same pool as the leaf pass: upper briefs are independent too.
    database, _ = db
    client = Paired()

    outcome = brief_upper(job(), JobContext(database), client=client)

    assert client.peak >= 2
    assert outcome["briefed"] == 2
    with database.connect() as conn:
        for node_id in _parents(database):
            assert briefs.get(conn, node_id) is not None


def test_an_echo_of_the_upper_prompt_is_retried_and_stored_flagged(
    db: Database,
) -> None:
    # a small local model's parents were the brief-upper prompt's own words
    database, _ = db
    with database.connect() as conn, conn:
        registry_store.replace(
            conn,
            "prompts",
            "brief-upper",
            json.dumps(
                {
                    "name": "brief-upper",
                    "role": "brief-upper",
                    "template": _default("brief-upper"),
                }
            ),
            None,
            "t",
        )

    class Echoing(FakeCompletion):
        def complete(self, request: CompletionRequest) -> CompletionResult:
            self.calls += 1
            return CompletionResult(ECHOED["brief-upper"], Usage(5, 5))

    client = Echoing()

    brief_upper(job(), JobContext(database), client=client)

    with database.connect() as conn:
        flags = [briefs.get(conn, n)["flagged"] for n in _parents(database)]
    assert client.calls == 4  # each parent retried once
    assert flags == ["echoes-the-prompt", "echoes-the-prompt"]


def test_a_stored_upper_brief_in_the_prompts_vocabulary_is_fresh_and_unlisted(
    db: tuple[Database, list[int]],
) -> None:
    # an upper brief's material is its child briefs, read back from the
    # store; a read that only knew member condensations would call it an echo
    database, _ = db
    with database.write() as conn:
        registry_store.replace(
            conn,
            "prompts",
            "brief-upper",
            json.dumps(
                {
                    "name": "brief-upper",
                    "role": "brief-upper",
                    "template": _default("brief-upper"),
                }
            ),
            None,
            "t",
        )
        # children in the prompt's vocabulary, in another order than the reply
        backwards = " ".join(reversed(ECHOED["brief-upper"].split()))
        conn.execute("UPDATE briefs SET text = ?", (backwards,))

    class Writing(FakeCompletion):
        def complete(self, request: CompletionRequest) -> CompletionResult:
            self.calls += 1
            return CompletionResult(ECHOED["brief-upper"], Usage(5, 5))

    first, second = Writing(), Writing()
    brief_upper(job(), JobContext(database), client=first)
    brief_upper(job(), JobContext(database), client=second)

    with database.connect() as conn:
        flags = [briefs.get(conn, n)["flagged"] for n in _parents(database)]
        listed = [i for i in briefs.unusable_in(conn, TREE) if i[1] == 1]
        stale = briefs.stale_or_missing(
            conn, TREE, 1, *_provenance(conn, _parents(database)[0])
        )
    assert first.calls == 2
    assert flags == ["", ""]
    assert listed == []
    assert stale == ()
    assert second.calls == 0


def _provenance(conn: object, node_id: int) -> tuple[str, str, str | None]:
    row = briefs.get(conn, node_id)  # type: ignore[arg-type]
    assert row is not None
    return row["prompt_hash"], row["model_name"], row["model_fingerprint"]


def test_a_relation_across_areas_reaches_both_upper_briefs(
    db: tuple[Database, list[int]],
) -> None:
    database, (a, b, c, _) = db
    with database.connect() as conn, conn:
        for node, path in ((a, "a.py"), (b, "b.py"), (c, "c.py")):
            section = add_section(conn, path, f"code of {path}".encode())
            conn.execute(
                "INSERT INTO node_members(node_id, section_id, attached, "
                "created_at) VALUES (?, ?, 0, 't')",
                (node, section),
            )
        conn.executemany(
            "INSERT INTO brief_uses(node_id, file, signature, statement) "
            "VALUES (?, ?, 's', ?)",
            [
                (a, "repo/c.py", "c publishes lost filings again"),
                (a, "repo/b.py", "b is in the same area"),
            ],
        )
    client = FakeCompletion()
    brief_upper(job(), JobContext(database), client=client)
    widgets, pipelines = client.contents
    assert "=== Outside this area ===" in widgets
    assert "- child brief C about pipelines" in widgets
    assert (
        "child brief A about widgets took from it (`repo/c.py`): "
        "c publishes lost filings again"
    ) in widgets
    assert "Its hazards: - lost on restart" in widgets
    assert "b is in the same area" not in widgets
    assert "- child brief A about widgets" in pipelines
    assert (
        "it took from child brief C about pipelines (`repo/c.py`)" in pipelines
    )


def test_no_relation_means_no_outside_section(db: Database) -> None:
    database, _ = db
    client = FakeCompletion()
    brief_upper(job(), JobContext(database), client=client)
    assert all("Outside this area" not in c for c in client.contents)


def test_a_new_relation_makes_the_area_brief_stale(
    db: tuple[Database, list[int]],
) -> None:
    database, (a, _, c, _) = db
    brief_upper(job(), JobContext(database), client=FakeCompletion())
    with database.connect() as conn, conn:
        for node, path in ((a, "a.py"), (c, "c.py")):
            section = add_section(conn, path, f"code of {path}".encode())
            conn.execute(
                "INSERT INTO node_members(node_id, section_id, attached, "
                "created_at) VALUES (?, ?, 0, 't')",
                (node, section),
            )
        conn.execute(
            "INSERT INTO brief_uses(node_id, file, signature, statement) "
            "VALUES (?, 'repo/c.py', 's', 'c sends it again')",
            (a,),
        )
    again = FakeCompletion()
    brief_upper(job(), JobContext(database), client=again)
    assert again.calls == 2


def _related(database: Database, a: int, c: int) -> None:
    """Leaf ``a`` took a statement from ``c``'s file ``repo/c.py``."""
    with database.connect() as conn, conn:
        for node, path in ((a, "a.py"), (c, "c.py")):
            conn.execute(
                "INSERT INTO node_members(node_id, section_id, attached, "
                "created_at) VALUES (?, ?, 0, 't')",
                (node, add_section(conn, path, f"code of {path}".encode())),
            )
        conn.execute(
            "INSERT INTO brief_uses(node_id, file, signature, statement) "
            "VALUES (?, 'repo/c.py', 's', 'c sends it again')",
            (a,),
        )


def test_new_wording_of_a_relation_makes_no_area_brief_stale(
    db: tuple[Database, list[int]],
) -> None:
    # a leaf re-briefed over the same files, a verdict of none on the file it
    # took from: the statement and the outside brief's words are model text,
    # and rewriting two area briefs for them is what cost a build its money
    database, (a, _, c, _) = db
    _related(database, a, c)
    brief_upper(job(), JobContext(database), client=FakeCompletion())
    with database.connect() as conn, conn:
        conn.execute(
            "UPDATE brief_uses SET statement = 'c resends, worded afresh'"
        )
        conn.execute(
            "UPDATE briefs SET text = 'child brief C, rewritten' "
            "WHERE node_id = ?",
            (c,),
        )
    again = FakeCompletion()
    brief_upper(job(), JobContext(database), client=again)
    assert again.calls == 0


def test_a_changed_relation_file_makes_the_areas_that_read_it_stale(
    db: tuple[Database, list[int]],
) -> None:
    database, (a, _, c, _) = db
    _related(database, a, c)
    brief_upper(job(), JobContext(database), client=FakeCompletion())
    with database.connect() as conn, conn:
        conn.execute("DELETE FROM node_members WHERE node_id = ?", (c,))
        conn.execute(
            "INSERT INTO node_members(node_id, section_id, attached, "
            "created_at) VALUES (?, ?, 0, 't')",
            (c, add_section(conn, "c.py", b"c.py now does something else")),
        )
    again = FakeCompletion()
    brief_upper(job(), JobContext(database), client=again)
    assert again.calls == 2  # the area that took from it, and its own


# What ``briefs.outside`` returned for the area of leaves a and b until
# migration 54, with ``_related`` below. A stored signature was made from
# these words; the backfill must read them as they were, not as briefs now
# words them.
OLD_OUTSIDE = (
    "- child brief C about pipelines: child brief C about pipelines\n"
    "  - child brief A about widgets took from it (`repo/c.py`): "
    "c sends it again\n"
    "  Its hazards: - lost on restart"
)


def _signed_the_old_way(database: Database, a: int, b: int) -> tuple[int, int]:
    brief_upper(job(), JobContext(database), client=FakeCompletion())
    first, second = _parents(database)
    old = hashlib.sha256(
        ",".join(
            [
                f"n{a}",
                f"n{b}",
                "o" + hashlib.sha256(OLD_OUTSIDE.encode()).hexdigest(),
            ]
        ).encode()
    ).hexdigest()
    with database.connect() as conn, conn:
        # the signature 0053 and earlier wrote for the first, a stale one for
        # the second (its members moved since it was written)
        conn.execute(
            "UPDATE briefs SET member_signature = ? WHERE node_id = ?",
            (old, first),
        )
        conn.execute(
            "UPDATE briefs SET member_signature = 'moved' WHERE node_id = ?",
            (second,),
        )
    return first, second


def test_an_upper_signed_the_old_way_is_resigned_not_made_stale(
    db: tuple[Database, list[int]],
) -> None:
    database, (a, b, c, _) = db
    _related(database, a, c)
    first, second = _signed_the_old_way(database, a, b)
    with database.connect() as conn, conn:
        upper_signature_over_files(conn)
    with database.connect() as conn:
        assert briefs.get(conn, first)["member_signature"] == (
            briefs.member_signature(conn, first)
        )
        assert briefs.get(conn, second)["member_signature"] == "moved"
    again = FakeCompletion()
    brief_upper(job(), JobContext(database), client=again)
    assert again.calls == 1  # only the one that was already stale


def test_the_resigning_does_not_follow_the_live_wording_of_outside(
    db: tuple[Database, list[int]], monkeypatch: pytest.MonkeyPatch
) -> None:
    # pre-54 trees upgrade the same however briefs words its outside text
    database, (a, b, c, _) = db
    _related(database, a, c)
    first, _ = _signed_the_old_way(database, a, b)
    monkeypatch.setattr(briefs, "outside", lambda *_: "reworded since")
    with database.connect() as conn, conn:
        upper_signature_over_files(conn)
    with database.connect() as conn:
        monkeypatch.undo()  # compare with the live signature, not a stub
        assert briefs.get(conn, first)["member_signature"] == (
            briefs.member_signature(conn, first)
        )


LONG_A = (
    "The widget module accepts an order, checks stock and reserves the items "
    "before it hands the order to the shipping module for dispatch."
)


def test_a_copy_stored_before_the_rule_is_listed_and_rewritten_once(
    db: tuple[Database, list[int]],
) -> None:
    # what an older gate wrote: the first child's brief as the area brief,
    # with no flag beside it
    database, (a, *_) = db
    with database.connect() as conn:
        first = int(
            conn.execute(
                "SELECT parent_id FROM node_children WHERE child_id = ?", (a,)
            ).fetchone()[0]
        )
    brief_upper(job(), JobContext(database), client=FakeCompletion())
    with database.connect() as conn, conn:
        conn.execute(
            "UPDATE briefs SET text = ? WHERE text LIKE 'child brief A%'",
            (LONG_A,),
        )
        conn.execute(
            "UPDATE briefs SET text = ?, flagged = '' WHERE node_id = ?",
            (f"# Widgets\n\n{LONG_A} It also does a little more.", first),
        )
    with database.connect() as conn:
        listed = [i for i in briefs.unusable_in(conn, TREE) if i[0] == first]
    assert [why for *_, why, _ in listed] == ["copies-a-child"]

    class Own(FakeCompletion):
        def complete(self, request: CompletionRequest) -> CompletionResult:
            self.calls += 1
            return CompletionResult(
                "Widgets reserve stock and gadgets ship the orders.",
                Usage(5, 5),
            )

    client = Own()
    brief_upper(job(), JobContext(database), client=client)
    assert client.calls == 1  # only the copy
    with database.connect() as conn:
        assert [i for i in briefs.unusable_in(conn, TREE) if i[1] == 1] == []


def test_an_area_brief_that_copies_one_child_is_asked_again_then_flagged(
    db: tuple[Database, list[int]],
) -> None:
    database, _ = db
    with database.connect() as conn, conn:
        conn.execute(
            "UPDATE briefs SET text = ? WHERE text LIKE 'child brief A%'",
            (LONG_A,),
        )

    class Copying(FakeCompletion):
        def complete(self, request: CompletionRequest) -> CompletionResult:
            self.calls += 1
            return CompletionResult(f"# Widgets\n\n{LONG_A}", Usage(5, 5))

    client = Copying()
    brief_upper(job(), JobContext(database), client=client)

    with database.connect() as conn:
        copied = briefs.get(conn, _parents(database)[0])["flagged"]
        later = briefs.stale_or_missing(
            conn,
            TREE,
            1,
            briefs.get(conn, _parents(database)[0])["prompt_hash"],
            MODEL,
        )
    assert client.calls == 3  # the copying parent twice, the other once
    assert copied == "copies-a-child"
    assert _parents(database)[0] not in later  # settled, not re-paid


def test_the_parts_line_tells_topics_from_areas(
    db: tuple[Database, list[int]],
) -> None:
    database, _ = db
    client = FakeCompletion()
    brief_upper(job(1), JobContext(database), client=client)
    assert all("THE PARTS BELOW ARE TOPICS." in c for c in client.contents)


def test_the_parts_line_says_areas_above_level_one(
    db: tuple[Database, list[int]],
) -> None:
    database, _ = db
    brief_upper(job(1), JobContext(database), client=FakeCompletion())
    first, second = _parents(database)
    with database.connect() as conn, conn:
        cluster_store.replace_level(
            conn, TREE, 2, [(0, first, False, None), (0, second, False, None)]
        )
    client = FakeCompletion()
    brief_upper(job(2), JobContext(database), client=client)
    assert client.contents
    assert all(
        "THE PARTS BELOW ARE AREAS, each made of topics." in c
        for c in client.contents
    )


def test_a_parent_whose_call_timed_out_is_left_for_the_next_run(
    db: Database,
) -> None:
    database, _ = db
    # the second parent's call is cut off: the run does not fail, it writes
    # the first and says one was left
    outcome = brief_upper(job(), JobContext(database), client=Timeout(on=2))

    assert outcome["briefed"] == 1 and outcome["topics_left"] == 1
    resumed = FakeCompletion()
    outcome = brief_upper(job(), JobContext(database), client=resumed)
    assert resumed.calls == 1 and "topics_left" not in outcome
