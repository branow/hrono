"""Lookups while writing a leaf brief, and the relations they leave behind."""

import json
from collections.abc import Iterator
from pathlib import Path

import numpy
import pytest

from hrono.cluster import store as cluster_store
from hrono.db import backfill
from hrono.db.database import Database
from hrono.ingest import store as istore
from hrono.ingest.identity import Address, content_hash
from hrono.jobs.ops import JobContext
from hrono.llm.client import CompletionRequest, CompletionResult, Usage
from hrono.llm.tools import SPENT, Toolbox
from hrono.registry import store as registry_store
from hrono.summarize import briefs, lookup, propagate
from hrono.summarize import store as condensations
from hrono.summarize.brief import brief
from tests.context import job_context
from tests.summarize.test_brief import (
    MODEL,
    TEMPLATE,
    TREE,
    job,
    register_brief_prompt,
    register_text_model,
)
from tests.summarize.test_propagate import AGREE, FakeJudge
from tests.summarize.test_propagate import _job as propagate_job


def _section(conn: object, path: str, body: bytes, i: int) -> int:
    istore.upsert_content(conn, content_hash(body), body)  # type: ignore[arg-type]
    section_id = istore.insert_section(
        conn,  # type: ignore[arg-type]
        source="repo",
        address=Address("git", "example.com/repo", path, "v1"),
        start=0,
        end=len(body),
        content_hash=content_hash(body),
        ordinal=i,
    )
    condensations.upsert(
        conn,  # type: ignore[arg-type]
        content_hash(body),
        MODEL,
        f"condensation of {path}",
        10,
        3,
    )
    return section_id


def _looking_tree(conn: object, on: bool = True) -> None:
    body = {"name": TREE, "sources": ["repo"], "lookups": on}
    registry_store.insert(conn, "trees", TREE, json.dumps(body), None, "t")  # type: ignore[arg-type]


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database.at(tmp_path / "hrono.db")
    with database.connect() as conn, conn:
        register_text_model(conn)
        register_brief_prompt(conn)
        judge = {
            "name": "judge",
            "role": "judge",
            "template": "S {source} M {summary}",
        }
        registry_store.insert(
            conn, "prompts", "judge", json.dumps(judge), None, "t"
        )
        s0 = _section(conn, "pay/worker.py", b"publish(FILER_SUBJECT)\n", 0)
        s1 = _section(conn, "filer/worker.py", b"subscribe(FILER_SUBJECT)\n", 1)
        cluster_store.replace_tree(
            conn,
            TREE,
            0,
            [(0, s0, False, None), (1, s1, False, None)],
            [(s0, [0.1]), (s1, [0.9])],
        )
    yield database
    database.close()


def _files() -> lookup.Files:
    return lookup.Files(
        {
            "source/repo/pay/worker.py": "a\npublish(FILER_SUBJECT)\nb\n",
            "source/repo/filer/worker.py": "subscribe(FILER_SUBJECT)\n",
            "condensed/repo/filer/worker.py.md": "Applies a filing.",
        }
    )


def test_grep_lists_files_or_shows_lines_with_context() -> None:
    files = _files()
    assert files.grep("FILER_SUBJECT", "source/**").splitlines() == [
        "source/repo/filer/worker.py",
        "source/repo/pay/worker.py",
    ]
    shown = files.grep("publish", "source/repo/pay", "content", 1)
    assert "source/repo/pay/worker.py:2: publish(FILER_SUBJECT)" in shown
    assert "source/repo/pay/worker.py:1: a" in shown


def test_a_lookup_that_finds_nothing_says_how_paths_begin() -> None:
    files = _files()
    assert "the sources are: repo" in files.read("source/pay/worker.py")
    assert "the sources are: repo" in files.grep("nowhere")
    assert files.grep("(").startswith("Not a regular expression")


def test_glob_and_read() -> None:
    files = _files()
    assert files.glob("condensed/**") == "condensed/repo/filer/worker.py.md"
    assert files.read("source/repo/pay/worker.py", 1, 1) == (
        "2\tpublish(FILER_SUBJECT)"
    )


def test_a_toolbox_stops_answering_past_its_budget() -> None:
    box = Toolbox(tools=lookup.TOOLS, answer=lambda n, a: "ok", most=1)
    assert box.call("Glob", {"pattern": "*"}) == "ok"
    assert box.call("Glob", {"pattern": "*.py"}) == SPENT
    assert len(box.calls) == 1


def test_split_keeps_only_declared_files_of_other_topics() -> None:
    text = (
        "The brief.\n\n## Used\n"
        "- condensed/repo/filer/worker.py.md: the filer applies it\n"
        "- source/repo/pay/worker.py: its own file\n"
        "- source/repo/nowhere.py: not in the tree\n"
        "- source/repo/filer/worker.py: the same file again\n"
        "\n## Lookups\n- FILER_SUBJECT: source/repo/filer/worker.py\n"
    )
    known = _files().texts
    body, uses = lookup.split(text, {"repo/pay/worker.py"}, known)
    assert body == "The brief."
    assert uses == (lookup.Use("repo/filer/worker.py", "the filer applies it"),)


def test_split_keeps_a_used_file_written_as_its_repository_path() -> None:
    text = (
        "The brief.\n\n## Used\n"
        "- `repo/filer/worker.py`: the filer applies it\n"
        "- repo/nowhere.py: not in the tree\n"
    )
    _, uses = lookup.split(text, set(), _files().texts)
    assert uses == (lookup.Use("repo/filer/worker.py", "the filer applies it"),)


class LookingWriter:
    """Looks one file up, then writes a brief that declares it."""

    def __init__(self) -> None:
        self.requests: list[CompletionRequest] = []
        self.answers: list[str] = []

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.requests.append(request)
        assert request.tools is not None
        self.answers.append(
            request.tools.call(
                "Grep", {"pattern": "subscribe", "path": "source/"}
            )
        )
        text = (
            "The topic publishes to FILER_SUBJECT and its consumer applies the "
            "filing.\n\n## Used\n"
            "- source/repo/filer/worker.py: the consumer subscribes\n"
            "- source/repo/pay/worker.py: own file\n"
            "\n## Lookups\n- FILER_SUBJECT: source/repo/filer/worker.py\n"
            "- sender: none (it receives nothing)\n"
        )
        return CompletionResult(text, Usage(40, 12))


def _pay_node(db: Database) -> int:
    with db.connect() as conn:
        return int(
            conn.execute(
                "SELECT m.node_id FROM node_members m JOIN sections s "
                "ON s.id = m.section_id WHERE s.path = 'pay/worker.py'"
            ).fetchone()[0]
        )


def test_a_looking_tree_stores_the_brief_and_its_relations(
    db: Database,
) -> None:
    with db.connect() as conn, conn:
        _looking_tree(conn)
    writer = LookingWriter()
    brief(job({"node": _pay_node(db)}), JobContext(db), client=writer)

    asked = writer.requests[0].content
    assert "=== source/repo/pay/worker.py ===" in asked  # the tools' paths
    assert "## Used" in asked
    assert writer.answers == ["source/repo/filer/worker.py"]
    with db.connect() as conn:
        row = briefs.get(conn, _pay_node(db))
        uses = conn.execute(
            "SELECT file, statement FROM brief_uses WHERE node_id = ?",
            (_pay_node(db),),
        ).fetchall()
    assert "## Used" not in row["text"] and "## Lookups" not in row["text"]
    assert [(u["file"], u["statement"]) for u in uses] == [
        ("repo/filer/worker.py", "the consumer subscribes")
    ]
    with db.connect() as conn:
        audit = json.loads(
            conn.execute(
                "SELECT lookups FROM briefs WHERE node_id = ?", (_pay_node(db),)
            ).fetchone()[0]
        )
    assert audit["calls"] == [
        ["Grep", {"pattern": "subscribe", "path": "source/"}]
    ]
    assert audit["account"] == (
        "- FILER_SUBJECT: source/repo/filer/worker.py\n"
        "- sender: none (it receives nothing)"
    )


def test_a_brief_written_without_lookups_is_asked_again_to_look(
    db: Database,
) -> None:
    class Hasty(LookingWriter):
        """Writes straight away the first time, as v10's briefs did."""

        def complete(self, request: CompletionRequest) -> CompletionResult:
            if not self.requests:
                self.requests.append(request)
                return CompletionResult(
                    "The topic publishes to FILER_SUBJECT.\n\n## Lookups\n"
                    "- FILER_SUBJECT: not searched\n",
                    Usage(30, 9),
                )
            return super().complete(request)

    with db.connect() as conn, conn:
        _looking_tree(conn)
    writer = Hasty()
    brief(job({"node": _pay_node(db)}), JobContext(db), client=writer)

    assert len(writer.requests) == 2
    assert "without a single lookup" in writer.requests[1].content
    with db.connect() as conn:
        row = briefs.get(conn, _pay_node(db))
        uses = conn.execute(
            "SELECT file FROM brief_uses WHERE node_id = ?", (_pay_node(db),)
        ).fetchall()
    assert "consumer applies the filing" in row["text"]
    assert [u["file"] for u in uses] == ["repo/filer/worker.py"]
    assert (row["input_tokens"], row["output_tokens"]) == (70, 21)


def test_a_connection_said_unsearched_is_asked_for_again(
    db: Database,
) -> None:
    class Partial(LookingWriter):
        """Looks once, but owns up to a connection it did not search."""

        def complete(self, request: CompletionRequest) -> CompletionResult:
            reply = super().complete(request)
            if len(self.requests) > 1:
                return reply
            return CompletionResult(
                reply.text + "- EMAIL_SUBJECT: not searched\n", reply.usage
            )

    with db.connect() as conn, conn:
        _looking_tree(conn)
    writer = Partial()
    brief(job({"node": _pay_node(db)}), JobContext(db), client=writer)

    assert len(writer.requests) == 2
    assert "- EMAIL_SUBJECT: not searched" in writer.requests[1].content
    with db.connect() as conn:
        audit = json.loads(
            conn.execute(
                "SELECT lookups FROM briefs WHERE node_id = ?", (_pay_node(db),)
            ).fetchone()[0]
        )
    assert len(audit["calls"]) == 2  # both asks' lookups are kept


def _account(line: str) -> str:
    return f"Brief.\n\n## Lookups\n- sender: source/repo/s.py\n{line}\n"


@pytest.mark.parametrize(
    "line",
    [
        "- C: not searched",
        "- E: not looked up (no lookups were run)",
        "- F: no lookups",
        "- G: Not Searched (behaviour not in this topic)",
    ],
)
def test_a_connection_never_searched_is_asked_for_again(line: str) -> None:
    assert lookup.unsearched(_account(line)) == (line,)


@pytest.mark.parametrize(
    "line",
    [
        "- A: source/repo/a.py",
        "- B: not found (searched: `B_SUBJECT`)",
        "- D: listed by grep, not read",
        "- H: found by grep, not opened",
        "- I: found, not pursued (a test helper)",
    ],
)
def test_a_connection_found_and_left_alone_is_accepted(line: str) -> None:
    assert lookup.unsearched(_account(line)) == ()


def test_unsearched_reads_only_the_account() -> None:
    assert lookup.unsearched("Brief. Not searched here.") == (lookup.NO_SENDER,)
    assert lookup.unsearched("Brief.\n\n## Lookups\n- A: x.py\n") == (
        lookup.NO_SENDER,
    )


def test_a_brief_that_looked_is_not_asked_again(db: Database) -> None:
    with db.connect() as conn, conn:
        _looking_tree(conn)
    writer = LookingWriter()
    brief(job({"node": _pay_node(db)}), JobContext(db), client=writer)
    assert len(writer.requests) == 1


def test_turning_lookups_on_rewrites_the_briefs(db: Database) -> None:
    class Plain:
        def complete(self, request: CompletionRequest) -> CompletionResult:
            assert request.tools is None
            return CompletionResult("A plain brief of this topic.", Usage(1, 1))

    brief(job(), JobContext(db), client=Plain())
    with db.connect() as conn:
        before = briefs.get(conn, _pay_node(db))["prompt_hash"]
    with db.connect() as conn, conn:
        _looking_tree(conn)
    writer = LookingWriter()
    brief(job(), JobContext(db), client=writer)
    assert len(writer.requests) == 2  # both topics are stale again
    with db.connect() as conn:
        assert briefs.get(conn, _pay_node(db))["prompt_hash"] != before
    assert TEMPLATE  # the stored prompt itself is unchanged


def _change_used_file(
    db: Database,
    where: str = "1 = 1",
    body: bytes = b"subscribe(FILER_SUBJECT)\nskip COMPLETED\n",
) -> None:
    with db.connect() as conn, conn:
        digest = content_hash(body)
        istore.upsert_content(conn, digest, body)
        conn.execute(
            "UPDATE sections SET content_hash = ? "
            f"WHERE path = 'filer/worker.py' AND {where}",
            (digest,),
        )
        condensations.upsert(
            conn, digest, MODEL, "Skips COMPLETED filings.", 1, 1
        )


def _with_relation(db: Database) -> int:
    with db.connect() as conn, conn:
        _looking_tree(conn)
    brief(job(), JobContext(db), client=LookingWriter())
    return _pay_node(db)


def test_a_changed_used_file_is_judged_and_a_material_change_rewrites(
    db: Database, tmp_path: Path
) -> None:
    node = _with_relation(db)
    _change_used_file(db)
    judge = FakeJudge("major")
    propagate.propagate(
        propagate_job(), job_context(db, tmp_path), client=judge
    )

    # the file is also the filer topic's own member: that leaf is judged for
    # its own change, and the pay leaf for the file it looked up
    assert judge.calls == 2 * AGREE
    asked = next(r.content for r in judge.requests if "LOOKED-UP" in r.content)
    assert "LOOKED-UP FILES THAT CHANGED" in asked
    assert "the consumer subscribes" in asked
    # the judge reads the file's lines before and after, not its condensation
    assert " subscribe(FILER_SUBJECT)\n+skip COMPLETED" in asked
    assert "+skip COMPLETED" in asked
    assert "Skips COMPLETED filings." not in asked
    with db.connect() as conn:
        assert briefs.get(conn, node)["stale"] == 1
        assert not lookup.changed_uses(conn, node)  # judged at this version


def test_a_changed_used_file_judged_none_is_not_judged_again(
    db: Database, tmp_path: Path
) -> None:
    node = _with_relation(db)
    _change_used_file(db)
    propagate.propagate(
        propagate_job(), job_context(db, tmp_path), client=FakeJudge("none")
    )
    again = FakeJudge("major")
    propagate.propagate(
        propagate_job(), job_context(db, tmp_path), client=again
    )
    assert again.calls == 0
    with db.connect() as conn:
        assert briefs.get(conn, node)["stale"] == 0


def test_the_tools_virtual_paths_become_repository_paths() -> None:
    text = (
        "See `condensed/repo/filer/config.py.md` and source/repo/README.md.\n"
        "\n## Used\n- source/repo/filer/worker.py: the consumer\n"
    )
    body, uses = lookup.split(text, set(), _files().texts)
    assert body == "See `repo/filer/config.py` and repo/README.md."
    assert uses == (lookup.Use("repo/filer/worker.py", "the consumer"),)


FILES = lookup.Files(
    {
        "source/repo/model.py": "\n".join(f"line {i}" for i in range(50)),
        "condensed/repo/model.py.md": "RULE: before_update sets PAID",
        "source/repo/own.py": "mine",
        "condensed/repo/own.py.md": "own condensed",
    }
)


def test_a_repeated_call_is_not_counted() -> None:
    tools = lookup.toolbox(FILES)
    first = tools.call("Read", {"path": "source/repo/model.py"})
    again = tools.call("Read", {"path": "source/repo/model.py"})
    assert "line 0" in first
    assert "before" in again and "line 0" not in again
    assert len(tools.calls) == 1


def test_reading_an_own_file_is_free() -> None:
    tools = lookup.toolbox(FILES, {"repo/own.py"})
    assert tools.call("Read", {"path": "source/repo/own.py"}) == lookup.OWN
    assert (
        tools.call("Read", {"path": "condensed/repo/own.py.md"}) == lookup.OWN
    )
    assert tools.calls == []


def test_a_slice_of_a_source_points_to_the_whole_file() -> None:
    sliced = FILES.read("source/repo/model.py", 10, 5)
    assert (
        "(lines 11-15 of 50; condensed/repo/model.py.md covers the whole file)"
    ) in sliced
    assert "covers the whole file" not in FILES.read("source/repo/model.py")


def test_a_slice_of_a_model_shows_what_runs_on_save() -> None:
    files = lookup.Files(
        {
            "source/repo/filing.py": "\n".join(f"line {i}" for i in range(50)),
            "condensed/repo/filing.py.md": (
                "ENTRY: `find_by_token` returns a filing.\n"
                "ENTRY: `on_change` listens on before_update for Filing.\n"
                "RULE: in on_change, if paid_at -> sets status PAID.\n"
                "STATES: DRAFT, PAID."
            ),
        }
    )
    sliced = files.read("source/repo/filing.py", 10, 5)
    assert "This file also runs on save:" in sliced
    assert "`on_change` listens on before_update" in sliced
    assert "RULE: in on_change, if paid_at -> sets status PAID." in sliced
    assert "find_by_token" not in sliced
    assert "STATES" not in sliced


def test_a_grep_into_a_model_shows_what_runs_on_save() -> None:
    files = lookup.Files(
        {
            "source/repo/filing.py": "def find_by_token():\n    pass",
            "condensed/repo/filing.py.md": (
                "ENTRY: `on_change` listens on before_update for Filing.\n"
                "RULE: in on_change, if paid_at -> sets status PAID."
            ),
        }
    )
    hit = files.grep("def find_by_token", "source/repo/**", "content")
    assert "source/repo/filing.py also runs on save:" in hit
    assert "sets status PAID" in hit
    assert "runs on save" not in files.grep("def find", "source/repo/**")
    in_condensed = files.grep("listens", "condensed/repo/**", "content")
    assert "condensed/repo/filing.py.md also runs on save:" in in_condensed


def _meanings() -> lookup.Meanings:
    """Two files on two axes; a question's words pick its axis."""

    def encode(texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] if "payment" in t else [0.0, 1.0] for t in texts]

    return lookup.Meanings(
        ("pay/api/events.py", "lear/filer/worker.py"),
        numpy.array([[1.0, 0.0], [0.0, 1.0]]),
        encode,
    )


def test_search_ranks_files_by_meaning() -> None:
    found = lookup.Files(
        {"condensed/pay/api/events.py.md": "Publishes payment events.\nIN: x"},
        meanings=_meanings(),
    )
    said = found.answer("Search", {"query": "who sends payment messages"})
    first = said.splitlines()[0]
    assert first == "source/pay/api/events.py - Publishes payment events."
    assert said.splitlines()[1] == "source/lear/filer/worker.py"


def test_search_is_offered_only_with_embeddings() -> None:
    names = {t.name for t in lookup.toolbox(lookup.Files({})).tools}
    assert "Search" not in names
    with_search = lookup.toolbox(lookup.Files({}, meanings=_meanings()))
    assert "Search" in {t.name for t in with_search.tools}
    said = lookup.Files({}).answer("Search", {"query": "payment"})
    assert said.startswith("Search by meaning is not available")


def test_a_brief_without_its_sender_line_is_asked_again() -> None:
    text = "Brief.\n\n## Lookups\n- A: source/repo/a.py\n"
    assert lookup.unsearched(text) == (lookup.NO_SENDER,)
    named = text + "- **sender**: not found (searched: `X`, Search `y`)\n"
    assert lookup.unsearched(named) == ()


def test_a_grep_also_shows_the_files_close_in_meaning() -> None:
    found = lookup.Files(
        {
            "source/pay/api/events.py": "publish(topic)",
            "source/lear/filer/worker.py": "read paymentToken",
            "condensed/pay/api/events.py.md": "Publishes payment events.",
        },
        meanings=_meanings(),
    )
    said = found.answer("Grep", {"pattern": "paymentToken"})
    hits, _, close = said.partition("Close in meaning, in other words:\n")
    assert hits.startswith("source/lear/filer/worker.py")
    assert close == "source/pay/api/events.py - Publishes payment events."


def test_the_judge_sees_only_the_sections_of_a_used_file_that_moved(
    db: Database, tmp_path: Path
) -> None:
    with db.connect() as conn, conn:
        _section(conn, "filer/worker.py", b"UNTOUCHED tail of the file\n", 2)
    _with_relation(db)
    _change_used_file(db, "ordinal = 1")
    judge = FakeJudge("none")
    propagate.propagate(
        propagate_job(), job_context(db, tmp_path), client=judge
    )
    asked = next(r.content for r in judge.requests if "LOOKED-UP" in r.content)
    assert "skip COMPLETED" in asked
    assert "UNTOUCHED" not in asked


def test_the_judge_sees_a_change_far_into_a_long_section(
    db: Database, tmp_path: Path
) -> None:
    # one section of 800 lines (over 30k chars) with line 700 changed: the
    # head of the section is not the change, the lines around it are
    lines = [f"filler line {i:04d} of the worker" for i in range(800)]
    _change_used_file(db, body="\n".join(lines).encode())
    _with_relation(db)
    lines[700] = "skip COMPLETED"
    _change_used_file(db, body="\n".join(lines).encode())
    judge = FakeJudge("none")
    propagate.propagate(
        propagate_job(), job_context(db, tmp_path), client=judge
    )
    asked = next(r.content for r in judge.requests if "LOOKED-UP" in r.content)
    assert asked.count("skip COMPLETED") == 2  # in AFTER and in DIFF
    assert "filler line 0699" in asked
    assert "filler line 0001" not in asked
    assert len(asked) < 6000


def test_a_used_file_with_no_stored_earlier_text_says_so(
    db: Database, tmp_path: Path
) -> None:
    # a row from before the hashes were kept (or one that moved before the
    # upgrade) has nothing to diff; the judge is told rather than shown a
    # made-up "before"
    node = _with_relation(db)
    with db.connect() as conn, conn:
        conn.execute(
            "UPDATE brief_uses SET hashes = '' WHERE node_id = ?", (node,)
        )
    _change_used_file(db)
    judge = FakeJudge("none")
    propagate.propagate(
        propagate_job(), job_context(db, tmp_path), client=judge
    )
    asked = next(r.content for r in judge.requests if "LOOKED-UP" in r.content)
    assert "BEFORE: (the earlier text was not kept)" in asked
    assert "skip COMPLETED" in asked


def test_the_upgrade_records_the_hashes_of_a_file_that_has_not_moved(
    db: Database,
) -> None:
    node = _with_relation(db)
    with db.connect() as conn, conn:
        conn.execute("UPDATE brief_uses SET hashes = ''")
        conn.execute(
            "INSERT INTO brief_uses(node_id, file, signature, statement) "
            "VALUES (?, 'repo/pay/worker.py', 'moved-before-upgrade', 's')",
            (node,),
        )
        backfill.brief_uses_hashes(conn)
        rows = dict(
            conn.execute("SELECT file, hashes FROM brief_uses").fetchall()
        )
    assert rows["repo/filer/worker.py"] == content_hash(
        b"subscribe(FILER_SUBJECT)\n"
    )
    assert rows["repo/pay/worker.py"] == ""  # it had moved: nothing to claim
