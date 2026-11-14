"""Removing a tree or a source takes its data with it; renaming a tree moves it.

Driven through the HTTP routes on a real database, with rows written the way
production writes them. Two trees over two sources, so a delete or a rename
that ignored the name could not pass.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from hrono.auth.users import create_user
from hrono.crypto.masterkey import reconcile
from hrono.db import journal
from hrono.db.database import open_database
from hrono.embed import store as embed_store
from hrono.ingest import store as istore
from hrono.ingest.identity import Address, content_hash
from hrono.recall import fts
from hrono.registry.collections.trees import tree_tables
from hrono.server.app import create_app
from hrono.summarize import briefs
from hrono.summarize.resolve import template_hash
from tests.registry.test_delete_impact import _brief, _register, _topic

KEY = Fernet.generate_key()
TEMPLATE = "Brief this group: {content}"


class Rig:
    def __init__(self, client: TestClient, conn: sqlite3.Connection) -> None:
        self.client = client
        self.conn = conn
        self.headers = {
            "Authorization": "Bearer " + create_user(conn, "w", "writer")[1]
        }

    def call(self, method: str, path: str, **kwargs: object):  # type: ignore[no-untyped-def]
        return self.client.request(method, path, headers=self.headers, **kwargs)

    def count(self, table: str, **where: object) -> int:
        clause = " AND ".join(f"{k} = ?" for k in where) or "1"
        return int(
            self.conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {clause}",  # noqa: S608
                tuple(where.values()),
            ).fetchone()[0]
        )


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    conn = open_database(tmp_path / "hrono.db")
    reconcile(conn, KEY)
    with TestClient(
        create_app(connection=conn, master_key=KEY, key_id=1)
    ) as client:
        yield Rig(client, conn)
    conn.close()


def _history(conn: sqlite3.Connection, tree: str, node: int) -> None:
    """One row in every table keyed by a tree's name, as a run leaves them."""
    with conn:
        conn.execute(
            "INSERT INTO jobs(id, tree, op, scope, status, created_at, "
            "updated_at) VALUES (?, ?, 'sync', '{}', 'succeeded', 't', 't')",
            (f"run-{tree}", tree),
        )
        conn.execute(
            "INSERT INTO update_log(tree, node_id, verdict, action, "
            "created_at) VALUES (?, ?, 'ok', 'keep', 't')",
            (tree, node),
        )
        conn.execute(
            "INSERT INTO misfit(tree, node_id, misfits, members, updated_at) "
            "VALUES (?, ?, 0, 1, 't')",
            (tree, node),
        )
        conn.execute(
            "INSERT INTO tree_batch(tree, batch) VALUES (?, 1)", (tree,)
        )
        conn.execute(
            "INSERT INTO recall_log(tree, user, question, hits, confident, "
            "asked_at) VALUES (?, 'u', 'q', 1, 1, 't')",
            (tree,),
        )
        conn.execute(
            "INSERT INTO exports(tree, levels, built_at, meta, archive) "
            "VALUES (?, 1, 't', '{}', x'00')",
            (tree,),
        )
        conn.execute(
            "INSERT INTO tree_health(tree, checked_at, report) "
            "VALUES (?, 't', '{}')",
            (tree,),
        )
        conn.execute(
            "INSERT INTO tree_upgrade(tree, state, plan, computed_at) "
            "VALUES (?, 's', '{}', 't')",
            (tree,),
        )
        conn.execute(
            "INSERT INTO section_coords(tree, section_id, dims, coords, "
            "created_at) SELECT ?, section_id, 2, x'00', 't' "
            "FROM node_members WHERE node_id = ?",
            (tree, node),
        )
        conn.execute(
            "INSERT INTO pending(tree, section_id, batch, created_at) "
            "SELECT ?, section_id, 1, 't' FROM node_members WHERE node_id = ?",
            (tree, node),
        )


@pytest.fixture
def two_trees(rig: Rig) -> Rig:
    conn = rig.conn
    _register(conn, "sources", name="a", type="git", url="x", auth={})
    _register(conn, "sources", name="b", type="git", url="y", auth={})
    _register(conn, "trees", name="keep", sources=["a"])
    _register(conn, "trees", name="smoke", sources=["b"])
    with conn:
        kept = _topic(conn, "keep", "a", "one.md")
        _brief(conn, kept, "m", TEMPLATE)
        for path in ("two.md", "three.md"):
            _brief(conn, _topic(conn, "smoke", "b", path), "m", TEMPLATE)
    _history(conn, "keep", kept)
    smoke = int(
        conn.execute(
            "SELECT MIN(id) FROM nodes WHERE tree = 'smoke'"
        ).fetchone()[0]
    )
    _history(conn, "smoke", smoke)
    return rig


def _rows(rig: Rig, tree: str) -> dict[str, int]:
    return {t: rig.count(t, tree=tree) for t in tree_tables(rig.conn)}


# a tree's tables are found from the schema; this is what they hold today, so
# a table left out of the fixture above fails here rather than going unseen
OWNED = {
    "jobs", "nodes", "section_coords", "tree_batch", "update_log", "misfit",
    "pending", "recall_log", "exports", "tree_health", "tree_upgrade",
}  # fmt: skip


def test_the_fixture_fills_every_table_a_tree_owns(two_trees: Rig) -> None:
    assert set(tree_tables(two_trees.conn)) == OWNED
    assert all(n > 0 for n in _rows(two_trees, "smoke").values())


def test_removing_a_tree_says_what_goes_then_removes_every_row_it_owns(
    two_trees: Rig,
) -> None:
    kept = _rows(two_trees, "keep")
    before = _rows(two_trees, "smoke")

    said = two_trees.call("DELETE", "/trees/smoke?dry_run=true").json()

    assert said["would_delete"] == "smoke"
    assert said["note"] == "tree smoke: 2 topics, 2 briefs, 1 run of history"
    assert _rows(two_trees, "smoke") == before  # a preview writes nothing
    assert two_trees.call("GET", "/trees/smoke").status_code == 200

    done = two_trees.call("DELETE", "/trees/smoke").json()

    assert done["deleted"] == "smoke"
    assert "EVERY" not in json.dumps(done)
    assert _rows(two_trees, "smoke") == dict.fromkeys(before, 0)
    assert two_trees.count("briefs") == 1  # the other tree's brief is intact
    assert _rows(two_trees, "keep") == kept
    assert two_trees.call("GET", "/trees/smoke").status_code == 404


def test_a_tree_with_a_job_waiting_is_not_removed(two_trees: Rig) -> None:
    with two_trees.conn:
        two_trees.conn.execute(
            "INSERT INTO jobs(id, tree, op, scope, status, created_at, "
            "updated_at, heartbeat) VALUES ('j', 'smoke', "
            "'sync', '{}', 'running', 't', 't', '9999')"
        )

    refused = two_trees.call("DELETE", "/trees/smoke")

    assert refused.status_code == 409
    assert (
        "a job is running on tree smoke" in refused.json()["error"]["message"]
    )
    assert two_trees.count("nodes", tree="smoke") == 2


def _section_bytes(rig: Rig, source: str, path: str, body: bytes) -> int:
    """A section, its passage, its vector and its text-index row."""
    conn = rig.conn
    digest = content_hash(body)
    address = Address("git", f"ex/{source}", path, "v1")
    with conn:
        istore.upsert_content(conn, digest, body)
        section = istore.insert_section(
            conn,
            source=source,
            address=address,
            start=0,
            end=len(body),
            content_hash=digest,
            ordinal=0,
        )
        passage = istore.insert_passage(
            conn,
            section_id=section,
            source=source,
            address=address,
            start=0,
            end=len(body),
            content_hash=digest,
            sp_paths=(),
            ordinal=0,
        )
        embed_store.upsert_vector(conn, digest, "emb", [0.1, 0.2])
        fts.index_passage(
            conn,
            passage_id=passage,
            source=source,
            path=path,
            body=body.decode(),
        )
    return section


def test_a_source_a_scoped_tree_names_is_not_removed(two_trees: Rig) -> None:
    refused = two_trees.call("DELETE", "/sources/b")

    assert refused.status_code == 409
    message = refused.json()["error"]["message"]
    assert "tree smoke" in message
    assert two_trees.call("GET", "/sources/b").status_code == 200


def test_removing_a_source_deletes_its_sections_passages_and_vectors(
    rig: Rig,
) -> None:
    _register(rig.conn, "sources", name="a", type="git", url="x", auth={})
    _register(rig.conn, "sources", name="b", type="git", url="y", auth={})
    _section_bytes(rig, "a", "one.md", b"alpha body\n")
    _section_bytes(rig, "b", "two.md", b"beta body\n")
    # the same bytes in both: the body and its vector must outlive one source
    _section_bytes(rig, "a", "same.md", b"shared body\n")
    _section_bytes(rig, "b", "same.md", b"shared body\n")
    with rig.conn:
        topic = _topic(rig.conn, "default", "b", "topic.md")
        _topic(rig.conn, "default", "a", "only-a.md")  # a body, no passage
        rig.conn.execute(
            "INSERT INTO source_state(source, version, synced_at) "
            "VALUES ('b', 'v', 't')"
        )
    before = {
        t: rig.count(t)
        for t in ("sections", "passages", "embeddings", "contents")
    }
    assert before == {
        "sections": 6,
        "passages": 4,
        "embeddings": 3,
        "contents": 5,
    }

    said = rig.call("DELETE", "/sources/b?dry_run=true").json()
    assert said["note"] == "source b: 3 sections from trees default"
    assert rig.count("sections", source="b") == 3

    rig.call("DELETE", "/sources/b")

    assert rig.count("sections", source="b") == 0
    assert rig.count("passages", source="b") == 0
    assert rig.count("source_state") == 0
    # `a` still reads 3 sections; its bodies and vectors stay, b-only ones go
    assert {
        t: rig.count(t)
        for t in ("sections", "passages", "embeddings", "contents")
    } == {"sections": 3, "passages": 2, "embeddings": 2, "contents": 3}
    assert (
        rig.conn.execute(
            "SELECT COUNT(*) FROM passages_fts WHERE source = 'b'"
        ).fetchone()[0]
        == 0
    )
    # the topic that held a b section is left for the next sync to repair
    assert rig.count("nodes", id=topic) == 1
    assert rig.count("node_members", node_id=topic) == 0


def test_a_tree_is_renamed_with_everything_it_owns(two_trees: Rig) -> None:
    kept = _rows(two_trees, "keep")
    before = _rows(two_trees, "smoke")
    fresh = (0, template_hash(TEMPLATE), "m")

    stale = briefs.stale_or_missing(two_trees.conn, "smoke", *fresh)
    said = two_trees.call(
        "POST", "/trees/smoke/rename", json={"name": "trial"}
    ).json()
    # the name enters no freshness test: the same topics, no more, need a brief
    assert briefs.stale_or_missing(two_trees.conn, "trial", *fresh) == stale

    assert said["renamed"] == "smoke" and said["to"] == "trial"
    assert said["outside"] == ["export folders made under the old name"]
    assert _rows(two_trees, "smoke") == dict.fromkeys(before, 0)
    assert _rows(two_trees, "trial") == before
    assert _rows(two_trees, "keep") == kept
    assert two_trees.call("GET", "/trees/smoke").status_code == 404
    config = two_trees.call("GET", "/trees/trial").json()
    assert config["name"] == "trial" and config["sources"] == ["b"]


def test_the_settings_file_is_named_only_when_a_project_uses_the_tree(
    two_trees: Rig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HRONO_HOME", str(home))
    (home / "agent.json").write_text(
        json.dumps({"projects": {"/p": {"tree": "keep"}}})
    )
    other = two_trees.call(
        "POST", "/trees/smoke/rename", json={"name": "trial"}
    ).json()
    (home / "agent.json").write_text(
        json.dumps({"projects": {"/p": {"tree": "trial"}}})
    )
    named = two_trees.call(
        "POST", "/trees/trial/rename", json={"name": "again"}
    ).json()

    assert not any("agent.json" in line for line in other["outside"])
    assert f"project entries in {home / 'agent.json'}" in named["outside"]


def test_a_name_that_is_not_one_is_refused_in_words(two_trees: Rig) -> None:
    spaced = two_trees.call(
        "POST", "/trees/smoke/rename", json={"name": "bad name!"}
    )
    long = two_trees.call(
        "POST", "/trees/smoke/rename", json={"name": "a" * 201}
    )
    written = two_trees.call(
        "PUT", "/sources/bad%20one", json={"name": "bad one", "type": "git"}
    )

    assert spaced.status_code == 400
    assert spaced.json()["error"]["message"] == (
        "A tree name has no spaces or slashes"
    )
    assert long.json()["error"]["message"] == (
        "A tree name is at most 200 characters"
    )
    # every collection's name field says it in words, not pydantic's pattern
    assert "pattern" not in written.text
    assert "A name has no spaces or slashes" in written.text


def test_a_taken_name_or_a_job_in_flight_refuses_a_rename(
    two_trees: Rig,
) -> None:
    taken = two_trees.call("POST", "/trees/smoke/rename", json={"name": "keep"})
    assert taken.status_code == 409
    assert "name taken" in taken.json()["error"]["message"]

    with two_trees.conn:
        two_trees.conn.execute(
            "INSERT INTO jobs(id, tree, op, scope, status, created_at, "
            "updated_at, heartbeat) VALUES ('j', 'smoke', "
            "'sync', '{}', 'running', 't', 't', '9999')"
        )
    busy = two_trees.call("POST", "/trees/smoke/rename", json={"name": "trial"})
    assert busy.status_code == 409
    assert "a job is running" in busy.json()["error"]["message"]

    missing = two_trees.call(
        "POST", "/trees/nope/rename", json={"name": "trial"}
    )
    assert missing.status_code == 404
    assert two_trees.count("nodes", tree="smoke") == 2  # nothing moved


def test_a_run_from_before_a_rename_reverts_under_the_new_name(
    two_trees: Rig,
) -> None:
    conn = two_trees.conn
    with conn, journal.recording("run-smoke"):
        conn.execute("UPDATE nodes SET title = 'moved' WHERE tree = 'smoke'")
        conn.execute("UPDATE misfit SET misfits = 1 WHERE tree = 'smoke'")
        conn.execute(
            "DELETE FROM nodes WHERE id = "
            "(SELECT MAX(id) FROM nodes WHERE tree = 'smoke')"
        )
    renamed = two_trees.call(
        "POST", "/trees/smoke/rename", json={"name": "trial"}
    )
    assert renamed.status_code == 200

    with conn:
        journal.revert(conn, "run-smoke", "w")

    # the undone rows come back under the tree's name now, not the old one
    assert _rows(two_trees, "smoke") == dict.fromkeys(OWNED, 0)
    assert two_trees.count("nodes", tree="trial") == 2
    assert two_trees.count("misfit", tree="trial") == 1


def test_removing_a_source_keeps_the_vectors_other_sources_cluster_on(
    rig: Rig,
) -> None:
    _register(rig.conn, "sources", name="a", type="git", url="x", auth={})
    _register(rig.conn, "sources", name="b", type="git", url="y", auth={})
    _section_bytes(rig, "a", "one.md", b"alpha body\n")
    _section_bytes(rig, "b", "two.md", b"beta body\n")
    # `a`'s section is clustered on the vector of its condensation, and its
    # path is stored as a body too: keyed by bytes no section holds
    condensed = b"alpha, condensed"
    path = b"one.md"
    with rig.conn:
        rig.conn.execute(
            "INSERT INTO condensations(content_hash, model_name, text, "
            "input_tokens, output_tokens, created_at) "
            "VALUES (?, 'c', ?, 1, 1, 't')",
            (content_hash(b"alpha body\n"), condensed.decode()),
        )
        for body in (condensed, path):
            istore.upsert_content(rig.conn, content_hash(body), body)
            embed_store.upsert_vector(
                rig.conn, content_hash(body), "emb", [0.3, 0.4]
            )
    kept = {t: rig.count(t) for t in ("embeddings", "contents")}

    rig.call("DELETE", "/sources/b")

    # only b's own body and vector went
    assert {t: rig.count(t) for t in ("embeddings", "contents")} == {
        t: n - 1 for t, n in kept.items()
    }
    assert rig.count("embeddings", content_hash=content_hash(condensed)) == 1
    assert rig.count("condensations") == 1


def test_removing_a_source_drops_the_vectors_only_it_used(rig: Rig) -> None:
    _register(rig.conn, "sources", name="a", type="git", url="x", auth={})
    _register(rig.conn, "sources", name="b", type="git", url="y", auth={})
    _section_bytes(rig, "a", "same.md", b"alpha body\n")
    _section_bytes(rig, "b", "same.md", b"beta body\n")
    _section_bytes(rig, "b", "only-b.md", b"gamma body\n")
    condensed = {"a": b"alpha, condensed", "b": b"beta, condensed"}
    with rig.conn:
        for source, body in (("a", b"alpha body\n"), ("b", b"beta body\n")):
            rig.conn.execute(
                "INSERT INTO condensations(content_hash, model_name, text, "
                "input_tokens, output_tokens, created_at) "
                "VALUES (?, 'c', ?, 1, 1, 't')",
                (content_hash(body), condensed[source].decode()),
            )
        # the condensation texts and the paths, as the blend stores them
        for body in (*condensed.values(), b"same.md", b"only-b.md"):
            istore.upsert_content(rig.conn, content_hash(body), body)
            embed_store.upsert_vector(
                rig.conn, content_hash(body), "emb", [0.3, 0.4]
            )

    rig.call("DELETE", "/sources/b")

    def held(body: bytes) -> int:
        return rig.count("embeddings", content_hash=content_hash(body))

    assert held(condensed["b"]) == 0  # its condensation text: nothing uses it
    assert held(b"only-b.md") == 0  # its own path
    assert held(condensed["a"]) == 1  # another source's text stays
    assert held(b"same.md") == 1  # a path a remaining section has stays
