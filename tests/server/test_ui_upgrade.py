"""Home and Health say what the next sync rewrites, before it runs.

A tree whose briefs were written by an older prompt is "up to date" by every
other measure; the sync that follows rewrites them at the admin's cost. The
page says so, with the count of model calls, and stops saying so once the
briefs are current.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from hrono.auth.users import create_user
from hrono.cluster import store as cluster_store
from hrono.crypto.masterkey import reconcile
from hrono.db.database import open_database
from hrono.health import upgrade
from hrono.ingest import store as istore
from hrono.ingest.identity import Address, content_hash
from hrono.registry import store as registry_store
from hrono.server.app import create_app
from hrono.summarize import briefs
from hrono.summarize.resolve import resolve_prompt, template_hash

KEY = Fernet.generate_key()
TREE = "default"


def _section(conn: object, path: str) -> int:
    body = f"{path} body\n".encode()
    digest = content_hash(body)
    istore.upsert_content(conn, digest, body)  # type: ignore[arg-type]
    return istore.insert_section(
        conn,  # type: ignore[arg-type]
        source="docs",
        address=Address("git", "ex/docs", path, "v1"),
        start=0,
        end=len(body),
        content_hash=digest,
        ordinal=0,
    )


class Tree:
    def __init__(self, client: TestClient, conn: object, nodes: list[int]):
        self.client = client
        self.conn = conn
        self.nodes = nodes

    def write_briefs(self, hash_: str) -> None:
        with self.conn:  # type: ignore[attr-defined]
            for node in self.nodes:
                briefs.upsert(
                    self.conn,  # type: ignore[arg-type]
                    node,
                    f"A summary of node {node}: what its members hold.",
                    model_name="brief",
                    prompt_name="brief",
                    prompt_hash=hash_,
                    member_signature="sig",
                    input_tokens=1,
                    output_tokens=1,
                )

    def home(self, lang: str = "") -> str:
        if lang:
            self.client.cookies.set("hrono_lang", lang)
        return self.client.get(f"/ui?tree={TREE}").text

    def health(self) -> str:
        return self.client.get(f"/ui/trees/{TREE}/triage").text


@pytest.fixture
def tree(tmp_path: Path) -> Iterator[Tree]:
    conn = open_database(tmp_path / "hrono.db")
    reconcile(conn, KEY)
    token = create_user(conn, "admin", "admin")[1]
    registry_store.insert(
        conn,
        "connections",
        "local",
        json.dumps(
            {
                "name": "local",
                "provider": "openai-compatible",
                "endpoint": "http://127.0.0.1:1/v1",
                "auth": {"method": "none"},
            }
        ),
        None,
        "t",
    )
    for role in ("brief", "brief-upper"):
        registry_store.insert(
            conn,
            "prompts",
            role,
            json.dumps(
                {"name": role, "role": role, "template": f"Write the {role}."}
            ),
            None,
            "t",
        )
        registry_store.insert(
            conn,
            "models",
            role,
            json.dumps(
                {
                    "name": role,
                    "kind": "text",
                    "connection": "local",
                    "model": "m",
                    "role": role,
                    "params": {},
                    "price": {
                        "input": 3.0,
                        "output": 15.0,
                        "cache_read": 0.3,
                        "cache_write": 3.75,
                    },
                }
            ),
            None,
            "t",
        )
    with conn:
        nodes = [
            cluster_store.add_leaf_node(
                conn, TREE, [(_section(conn, f"{i}.md"), False, None)]
            )
            for i in range(3)
        ]
    app = create_app(connection=conn, master_key=KEY, key_id=1)
    with TestClient(app) as client:
        client.app.state.worker.stop()  # type: ignore[attr-defined]
        client.app.state.worker.join(timeout=5)  # type: ignore[attr-defined]
        client.post("/ui/login", data={"token": token})
        yield Tree(client, conn, nodes)
    conn.close()


def test_briefs_from_an_older_prompt_are_announced_with_their_cost(
    tree: Tree,
) -> None:
    tree.write_briefs("an-older-prompt")

    home = tree.home()
    health = tree.health()

    assert 'id="rewrite"' in home
    assert "3 briefs were written by an older prompt" in home
    assert "about 3 model calls" in home
    assert "A second sync with nothing changed costs nothing." in home
    assert "/triage?tree=default#rewrite" in home
    assert 'id="rewrite"' in health
    assert health.count("written by an older prompt</td>") == 3


def test_the_cost_counts_the_cache_tokens_the_ledger_measured(
    tree: Tree,
) -> None:
    tree.write_briefs("an-older-prompt")
    bare = upgrade.plan(tree.conn, TREE).usd  # type: ignore[arg-type]
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "INSERT INTO llm_calls (model, role, provider, input_tokens, "
            "output_tokens, cache_read_tokens, cache_creation_tokens, "
            "duration_ms, ok, created_at) VALUES ('brief', 'brief', 'x', 2, "
            "1, 1000000, 1000000, 1, 1, 't')"
        )

    full = upgrade.plan(tree.conn, TREE).usd  # type: ignore[arg-type]

    # three leaf briefs, each a million cache reads and writes: 3 * 4.05
    assert bare is not None and full is not None
    assert round(full - bare, 2) == 12.15
    assert f"${full:,.2f}" in tree.home()


def test_the_cache_tokens_are_this_trees_own(tree: Tree) -> None:
    # another tree's prompts are cached at their own size: its rows must not
    # move this tree's price while this tree has rows of its own
    tree.write_briefs("an-older-prompt")
    bare = upgrade.plan(tree.conn, TREE).usd  # type: ignore[arg-type]
    with tree.conn:  # type: ignore[attr-defined]
        for job, name, cached in (
            ("job_here", TREE, 1_000_000),
            ("job_there", "other", 9_000_000),
        ):
            tree.conn.execute(  # type: ignore[attr-defined]
                "INSERT INTO jobs (id, tree, op, scope, status, created_at, "
                "updated_at) VALUES (?, ?, 'brief', '{}', 'succeeded', 't', "
                "'t')",
                (job, name),
            )
            tree.conn.execute(  # type: ignore[attr-defined]
                "INSERT INTO llm_calls (job_id, model, role, provider, "
                "input_tokens, output_tokens, cache_read_tokens, "
                "cache_creation_tokens, duration_ms, ok, created_at) VALUES "
                "(?, 'brief', 'brief', 'x', 2, 1, ?, ?, 1, 1, 't')",
                (job, cached, cached),
            )

    full = upgrade.plan(tree.conn, TREE).usd  # type: ignore[arg-type]

    # three leaf briefs at this tree's million reads and writes: 3 * 4.05
    assert bare is not None and full is not None
    assert round(full - bare, 2) == 12.15


def test_current_briefs_say_nothing(tree: Tree) -> None:
    _, template = resolve_prompt(tree.conn, "brief")  # type: ignore[arg-type]
    tree.write_briefs(template_hash(template))

    assert 'id="rewrite"' not in tree.home()
    assert 'id="rewrite"' not in tree.health()


def test_the_announcement_reads_in_ukrainian(tree: Tree) -> None:
    tree.write_briefs("an-older-prompt")

    home = tree.home("uk")

    assert "Наступне оновлення перепише частину цього дерева" in home
    # the second sync is free, not the next one, which this line prices
    assert "Друге оновлення без змін нічого не коштує." in home


def _moving_and_over_the_cap(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every member has a condensation the tree never embedded, and each topic
    is over the cap, so the sync splits each one in two."""
    monkeypatch.setattr(upgrade, "MAX_CAP", 0)
    with tree.conn:  # type: ignore[attr-defined]
        for name, kind, role in (
            ("emb", "embedding", None),
            ("cd", "text", "condense"),
        ):
            registry_store.insert(
                tree.conn,  # type: ignore[arg-type]
                "models",
                name,
                json.dumps(
                    {
                        "name": name,
                        "kind": kind,
                        "connection": None if role is None else "local",
                        "model": "m",
                        "role": role,
                        "params": {},
                        "price": None,
                    }
                ),
                None,
                "t",
            )
        for row in tree.conn.execute(
            "SELECT content_hash FROM sections"
        ).fetchall():  # type: ignore[attr-defined]
            tree.conn.execute(  # type: ignore[attr-defined]
                "INSERT INTO condensations VALUES (?, 'cd', ?, 1, 1, 't')",
                (row["content_hash"], f"condensed {row['content_hash']}"),
            )


def test_sections_moving_to_their_condensations_are_announced(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    # briefs are current; what is left is placement: the sync splits each
    # topic in two and briefs both halves
    _, template = resolve_prompt(tree.conn, "brief")  # type: ignore[arg-type]
    tree.write_briefs(template_hash(template))
    _moving_and_over_the_cap(tree, monkeypatch)

    home = tree.home()

    assert "3 sections move to their condensation&#39;s topic" in home
    assert "about 6 model calls" in home


def test_a_condensation_the_model_has_embedded_is_not_moving(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    _moving_and_over_the_cap(tree, monkeypatch)
    conn = tree.conn
    assert upgrade.moving_sections(conn, TREE) == 3  # type: ignore[arg-type]
    texts = [
        str(r["text"])
        for r in conn.execute(  # type: ignore[attr-defined]
            "SELECT text FROM condensations ORDER BY content_hash"
        )
    ]

    def embed(text: str, model: str) -> None:
        digest = content_hash(text.encode())
        with conn:  # type: ignore[attr-defined]
            istore.upsert_content(conn, digest, text.encode())  # type: ignore[arg-type]
            conn.execute(  # type: ignore[attr-defined]
                "INSERT INTO embeddings VALUES (?, ?, 1, x'00', 't')",
                (digest, model),
            )

    embed(
        texts[0], "another-model"
    )  # a vector by a model that is not the tree's
    assert upgrade.moving_sections(conn, TREE) == 3  # type: ignore[arg-type]
    embed(texts[0], "emb")
    embed(texts[1], "emb")
    assert upgrade.moving_sections(conn, TREE) == 1  # type: ignore[arg-type]


def test_an_older_brief_over_a_topic_that_splits_is_not_paid_for_itself(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    # the sync splits before it writes a brief: each older topic is briefed
    # as its two halves, never once more as itself (6 calls, not 9)
    tree.write_briefs("an-older-prompt")
    _moving_and_over_the_cap(tree, monkeypatch)

    home = tree.home()

    assert "3 briefs were written by an older prompt" in home
    assert "about 6 model calls" in home


def test_an_older_topic_above_a_split_is_paid_for_once(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    # the parent is older AND above topics that split: one brief-upper call
    # (6 halves + 1 parent = 7), not one for each reason (8)
    with tree.conn:  # type: ignore[attr-defined]
        parent = tree.conn.execute(  # type: ignore[attr-defined]
            "INSERT INTO nodes(tree, level, label, created_at) "
            "VALUES (?, 1, 0, 't')",
            (TREE,),
        ).lastrowid
        for leaf in tree.nodes:
            cluster_store.add_child(
                tree.conn,  # type: ignore[arg-type]
                int(parent),
                leaf,
                attached=False,
                similarity=None,
            )
    tree.nodes.append(int(parent))
    tree.write_briefs("an-older-prompt")
    _moving_and_over_the_cap(tree, monkeypatch)

    assert "about 7 model calls" in tree.home()


def _second_member(tree: Tree, node: int, path: str) -> None:
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "INSERT INTO node_members (node_id, section_id, attached, "
            "created_at) VALUES (?, ?, 0, 't')",
            (node, _section(tree.conn, path)),
        )


def _misfit(tree: Tree, node: int, misfits: int, members: int) -> None:
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "INSERT INTO misfit (tree, node_id, misfits, members, "
            "updated_at) VALUES (?, ?, ?, ?, 't')",
            (TREE, node, misfits, members),
        )


def _one_older_two_current(tree: Tree) -> None:
    _, template = resolve_prompt(tree.conn, "brief")  # type: ignore[arg-type]
    tree.write_briefs(template_hash(template))
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "UPDATE briefs SET prompt_hash = 'an-older-prompt' "
            "WHERE node_id = ?",
            (tree.nodes[0],),
        )


def test_a_topic_repair_will_shed_sections_from_is_briefed_again(
    tree: Tree,
) -> None:
    # the sync's repair migrates the sections of a topic over the misfit
    # threshold, and its brief is written again (25 calls said, 28 made)
    _one_older_two_current(tree)
    _second_member(tree, tree.nodes[1], "extra.md")
    _misfit(tree, tree.nodes[1], 1, 2)

    assert "about 2 model calls" in tree.home()


def test_a_topic_within_the_misfit_threshold_is_not_counted(
    tree: Tree,
) -> None:
    _one_older_two_current(tree)
    _second_member(tree, tree.nodes[1], "extra.md")
    _misfit(tree, tree.nodes[1], 0, 2)

    assert "about 1 model call" in tree.home()


def test_a_topic_already_counted_is_not_counted_for_its_migration(
    tree: Tree,
) -> None:
    _one_older_two_current(tree)
    _second_member(tree, tree.nodes[0], "extra.md")
    _misfit(tree, tree.nodes[0], 2, 2)  # older AND shedding: one brief

    assert "about 1 model call" in tree.home()
