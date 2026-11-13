"""A reply that is not a brief never stands, and only it is rewritten."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from hrono import pins
from hrono.auth.users import create_user
from hrono.crypto.masterkey import reconcile
from hrono.db.database import Database, open_database
from hrono.health.triage import survey
from hrono.jobs.ops import JobContext
from hrono.llm.client import CompletionRequest, CompletionResult, Usage
from hrono.registry import store as registry_store
from hrono.server.app import create_app
from hrono.summarize import briefs
from hrono.summarize.brief import brief
from hrono.tree.maintain import maintain
from tests.context import job_context
from tests.summarize.test_brief import MODEL, TREE, db, job  # noqa: F401
from tests.summarize.test_shape import ECHOED, _default
from tests.tree.test_maintain import (
    FakeCompletion,
    fake_build,
    fake_encoder,
    make_repo,
)
from tests.tree.test_maintain import job as maintain_job
from tests.tree.test_maintain import register as register_tree

GOOD = "This topic groups the parsers that read the configuration files."
CHATTER = (
    "There's no task here — your message is just system context, no actual "
    "child briefs to condense. Paste the briefs and I'll merge them."
)


class Answering:
    """Talks back for one node's content until told to behave."""

    def __init__(self, refuse: str | None) -> None:
        self.refuse = refuse
        self.calls = 0

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.calls += 1
        if self.refuse is not None and self.refuse in request.content:
            return CompletionResult(CHATTER, Usage(5, 5))
        return CompletionResult(GOOD, Usage(5, 5))


def _rows(database: Database) -> dict[int, tuple[str, str, str]]:
    with database.connect() as conn:
        return {
            int(r["node_id"]): (r["text"], r["flagged"], r["created_at"])
            for r in conn.execute(
                "SELECT node_id, text, flagged, created_at FROM briefs"
            ).fetchall()
        }


def _briefless(database: Database) -> int:
    with database.connect() as conn:
        items = {item.kind: item.count for item in survey(conn, TREE)}
    return items["topics with no usable brief, or a stale one"]


@pytest.fixture
def written(db: Database) -> Iterator[Database]:  # noqa: F811
    # the condensation of a.py makes the model talk back, the other is fine
    brief(job(), JobContext(db), client=Answering("condensation of a.py"))
    yield db


def test_a_reply_that_talks_back_is_stored_flagged_and_counted(
    written: Database,
) -> None:
    rows = _rows(written)

    flags = sorted(flag for _, flag, _ in rows.values())
    assert flags == ["", "talks-to-the-caller"]
    assert _briefless(written) == 1


def test_a_talk_back_is_not_re_paid_until_something_it_rests_on_moves(
    written: Database,
) -> None:
    # asked twice inside the call and flagged: the same members, prompt and
    # model talk back again, so a later run leaves it listed and unpaid
    before = _rows(written)
    behaving = Answering(None)

    outcome = brief(job(), JobContext(written), client=behaving)

    assert behaving.calls == 0
    assert outcome["briefed"] == 0
    assert _rows(written) == before
    assert _briefless(written) == 1  # still listed
    flagged = next(n for n, (_, flag, _) in before.items() if flag)
    with written.write() as conn:  # its members changed: the one more try
        conn.execute(
            "UPDATE briefs SET member_signature = 'moved' WHERE node_id = ?",
            (flagged,),
        )
    outcome = brief(job(), JobContext(written), client=behaving)
    after = _rows(written)
    assert behaving.calls == 1
    assert outcome["briefed"] == 1
    assert after[flagged][:2] == (GOOD, "")
    assert _briefless(written) == 0


def test_a_brief_stored_before_the_rule_is_caught_by_it(
    written: Database,
) -> None:
    # what an older gate wrote: the chatter, with no flag beside it
    with written.write() as conn:
        good = next(n for n, (_, flag, _) in _rows(written).items() if not flag)
        row = briefs.get(conn, good)
        briefs.upsert(
            conn,
            good,
            CHATTER,
            model_name=row["model_name"],
            prompt_name=row["prompt_name"],
            prompt_hash=row["prompt_hash"],
            member_signature=row["member_signature"],
            input_tokens=1,
            output_tokens=1,
            model_fingerprint=row["model_fingerprint"],
        )
        found = briefs.unusable(conn, briefs.get(conn, good))

    assert found == "talks-to-the-caller"
    assert _briefless(written) == 2


def test_a_pinned_brief_is_a_persons_and_is_not_counted(
    written: Database,
) -> None:
    flagged = next(n for n, (_, flag, _) in _rows(written).items() if flag)
    with written.write() as conn:
        pins.pin(conn, pins.BRIEF, flagged, "kept as written")

    assert _briefless(written) == 0


def test_the_stored_non_briefs_are_listed(written: Database) -> None:
    with written.connect() as conn:
        found = briefs.unusable_in(conn, TREE)

    assert [(why, text) for _, _, why, text in found] == [
        ("talks-to-the-caller", CHATTER)
    ]


def _default_prompts(conn: object) -> None:
    """The seeded brief prompts, the ones the echoed brief repeats."""
    for name in ECHOED:
        registry_store.replace(
            conn,  # type: ignore[arg-type]
            "prompts",
            name,
            json.dumps(
                {"name": name, "role": name, "template": _default(name)}
            ),
            None,
            "t",
        )


class Echoing:
    """Answers every brief with an echo of its prompt."""

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.calls += 1
        return CompletionResult(ECHOED["brief"], Usage(5, 5))


def test_an_echo_of_the_prompt_is_retried_and_stored_flagged(
    db: Database,  # noqa: F811
) -> None:
    with db.connect() as conn, conn:
        _default_prompts(conn)
    client = Echoing()

    brief(job(), JobContext(db), client=client)

    flags = sorted(flag for _, flag, _ in _rows(db).values())
    assert client.calls == 4  # two topics, each retried once
    assert flags == ["echoes-the-prompt", "echoes-the-prompt"]
    assert _briefless(db) == 2


@pytest.fixture
def echoed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A built tree holding one level-0 brief that echoes its prompt, stored
    with no flag, as an older gate left it."""
    monkeypatch.chdir(tmp_path)
    url = make_repo(tmp_path / "src-repo", files=9)
    database = Database.at(tmp_path / "hrono.db")
    with database.connect() as conn, conn:
        register_tree(conn, url)
        _default_prompts(conn)
    maintain(
        maintain_job(),
        job_context(database, tmp_path),
        encoder_for=fake_encoder,
        client=FakeCompletion(),
        build=fake_build,
    )
    with database.write() as conn:
        node = conn.execute(
            "SELECT b.node_id FROM briefs b JOIN nodes n ON n.id = b.node_id "
            "WHERE n.level = 0 ORDER BY b.node_id LIMIT 1"
        ).fetchone()[0]
        row = briefs.get(conn, node)
        briefs.upsert(
            conn,
            node,
            ECHOED["brief"],
            model_name=row["model_name"],
            prompt_name=row["prompt_name"],
            prompt_hash=row["prompt_hash"],
            member_signature=row["member_signature"],
            input_tokens=1,
            output_tokens=1,
            model_fingerprint=row["model_fingerprint"],
            members=row["members"],
        )
    database.close()
    yield tmp_path


KEY = Fernet.generate_key()


def _listed(root: Path, reader: str) -> dict[str, object]:
    conn = open_database(root / "hrono.db")
    reconcile(conn, KEY)
    token = create_user(conn, reader, "reader")[1]
    conn.commit()
    app = create_app(connection=conn, master_key=KEY, key_id=1)
    with TestClient(app) as http:
        app.state.worker.stop()
        app.state.worker.join(timeout=5)
        listed = http.get(
            f"/trees/{TREE}/unusable-briefs",
            headers={"Authorization": f"Bearer {token}"},
        ).json()
    conn.close()
    return listed


def test_a_stored_echo_is_listed_and_rewritten_by_the_next_maintain(
    echoed: Path,
) -> None:
    before = _listed(echoed, "rita")
    database = Database.at(echoed / "hrono.db")
    client = FakeCompletion()

    maintain(
        maintain_job(),
        job_context(database, echoed),
        encoder_for=fake_encoder,
        client=client,
        build=fake_build,
    )

    with database.connect() as conn:
        left = [text for (text,) in conn.execute("SELECT text FROM briefs")]
    database.close()
    assert [(b["level"], b["why"]) for b in before["briefs"]] == [
        (0, "echoes-the-prompt")
    ]
    assert ECHOED["brief"] not in left
    assert _listed(echoed, "rob")["count"] == 0
    assert client.calls == 1  # that brief alone: everything else held


def test_a_stubborn_echo_is_not_re_paid_until_something_it_rests_on_moves(
    db: Database,  # noqa: F811
) -> None:
    with db.connect() as conn, conn:
        _default_prompts(conn)
    first = Echoing()
    brief(job(), JobContext(db), client=first)
    second = Echoing()

    brief(job(), JobContext(db), client=second)

    assert first.calls == 4
    assert second.calls == 0  # settled: same members, prompt and model
    assert _briefless(db) == 2  # still listed as not a brief

    with db.write() as conn:
        conn.execute("UPDATE briefs SET member_signature = 'moved'")
    third = Echoing()
    brief(job(), JobContext(db), client=third)
    assert third.calls == 4  # a moved member is the "until"


def test_a_settled_echo_is_settled_and_a_scoped_rewrite_leaves_it(
    db: Database,  # noqa: F811
) -> None:
    with db.connect() as conn, conn:
        _default_prompts(conn)
    brief(job(), JobContext(db), client=Echoing())
    node = next(iter(_rows(db)))
    again = Echoing()

    done = brief(job({"node": node}), JobContext(db), client=again)

    assert again.calls == 0
    assert done["briefed"] == 0
    with db.connect() as conn:
        assert briefs.settled(conn, node)
        with conn:
            conn.execute(
                "UPDATE briefs SET flagged = 'talks-back', text = ? "
                "WHERE node_id = ?",
                ("Could you tell me more?", node),
            )
        # a talk-back is asked twice like an echo, so it settles too
        assert briefs.settled(conn, node)
        with conn:
            conn.execute(
                "UPDATE briefs SET flagged = 'echoes-the-prompt', text = ? "
                "WHERE node_id = ?",
                (ECHOED["brief"], node),
            )
        assert briefs.settled(conn, node)
        with conn:
            conn.execute("UPDATE briefs SET member_signature = 'moved'")
        assert not briefs.settled(conn, node)  # its "until" has come


class Writing:
    """Answers every brief with one fixed, honest reply."""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls = 0

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.calls += 1
        return CompletionResult(self.reply, Usage(5, 5))


def test_a_stored_brief_in_the_prompts_vocabulary_is_fresh_and_unlisted(
    db: Database,  # noqa: F811
) -> None:
    with db.write() as conn:
        _default_prompts(conn)
        # members that use the very words the default prompt is made of
        conn.execute("UPDATE condensations SET text = ?", (ECHOED["brief"],))
    first = Writing(ECHOED["brief"])
    brief(job(), JobContext(db), client=first)
    second = Writing(ECHOED["brief"])

    brief(job(), JobContext(db), client=second)

    with db.connect() as conn:
        listed = briefs.unusable_in(conn, TREE)
        rows = conn.execute("SELECT flagged FROM briefs").fetchall()
    assert [r["flagged"] for r in rows] == ["", ""]
    assert first.calls == 2
    assert listed == ()  # read from the stored text and its material
    assert _briefless(db) == 0
    assert second.calls == 0


def test_a_cached_condensation_of_another_model_is_not_the_material(
    db: Database,  # noqa: F811
) -> None:
    with db.write() as conn:
        _default_prompts(conn)
    first = Echoing()
    brief(job(), JobContext(db), client=first)
    with db.write() as conn:
        # an earlier condense model's cache: same sections, other words
        conn.execute(
            "INSERT INTO condensations (content_hash, model_name, text, "
            "input_tokens, output_tokens, created_at) "
            "SELECT content_hash, 'old-' || model_name, ?, 1, 1, created_at "
            "FROM condensations WHERE model_name = ?",
            (ECHOED["brief"], MODEL),
        )
    second = Echoing()

    brief(job(), JobContext(db), client=second)

    assert first.calls == 4
    assert second.calls == 0  # still settled: the cache is not its material


def test_a_scoped_job_gates_and_reads_the_same_condense_model(
    db: Database,  # noqa: F811
) -> None:
    # two text models and no roles: only the job's scope can pick one, and the
    # read side has no job. The brief records what it was written from.
    other = {
        "name": "other",
        "kind": "text",
        "connection": "anthropic",
        "model": "claude-other",
        "params": {},
    }
    with db.write() as conn:
        _default_prompts(conn)
        registry_store.insert(
            conn, "models", "other", json.dumps(other), None, "t"
        )
        conn.execute("UPDATE condensations SET text = ?", (ECHOED["brief"],))
    scoped = job({"type": "model", "name": MODEL})
    first = Writing(ECHOED["brief"])
    brief(scoped, JobContext(db), client=first)
    second = Writing(ECHOED["brief"])

    brief(scoped, JobContext(db), client=second)

    with db.connect() as conn:
        listed = briefs.unusable_in(conn, TREE)
        flags = [
            r["flagged"] for r in conn.execute("SELECT flagged FROM briefs")
        ]
    assert flags == ["", ""]
    assert first.calls == 2
    assert listed == ()
    assert _briefless(db) == 0
    assert second.calls == 0
