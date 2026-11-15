"""Home and Health say what the next sync rewrites, before it runs.

A tree whose briefs were written by an older prompt is "up to date" by every
other measure; the sync that follows rewrites them at the admin's cost. The
page says so, with the count of model calls, and stops saying so once the
briefs are current.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from hrono.auth.users import create_user
from hrono.cluster import monitor, repair
from hrono.cluster import store as cluster_store
from hrono.crypto.masterkey import reconcile
from hrono.db.database import open_database
from hrono.embed.store import upsert_vector
from hrono.health import report, upgrade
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

    def worked_out(self) -> None:
        """What the worker does after a start or a change, done here."""
        upgrade.refresh(self.client.app.state.db, TREE)  # type: ignore[attr-defined]

    def home(self, lang: str = "") -> str:
        if lang:
            self.client.cookies.set("hrono_lang", lang)
        self.worked_out()
        return self.client.get(f"/ui?tree={TREE}").text

    def health(self) -> str:
        self.worked_out()
        return self.client.get(f"/ui/trees/{TREE}/triage").text


@pytest.fixture
def tree(tmp_path: Path) -> Iterator[Tree]:
    yield from _tree(tmp_path, kept=False)


@pytest.fixture
def working_tree(tmp_path: Path) -> Iterator[Tree]:
    """The same, with the keeper of the answer running."""
    yield from _tree(tmp_path, kept=True)


def _tree(tmp_path: Path, *, kept: bool) -> Iterator[Tree]:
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
        client.post("/ui/login", data={"token": token})
        client.app.state.worker.stop()  # type: ignore[attr-defined]
        client.app.state.worker.join(timeout=5)  # type: ignore[attr-defined]
        # a borrowed connection starts no keeper of its own: these tests
        # start one, stopped (it only keeps the ask) unless they want it to run
        db = client.app.state.db  # type: ignore[attr-defined]
        upgrade.serve(db)
        if not kept:
            upgrade.keeper(db).stop()  # type: ignore[union-attr]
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

    assert "3 sections are placed again by their condensation" in home
    assert "move to their condensation" not in home
    assert "about 6 model calls" in home


def test_sections_placed_again_read_in_ukrainian(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, template = resolve_prompt(tree.conn, "brief")  # type: ignore[arg-type]
    tree.write_briefs(template_hash(template))
    _moving_and_over_the_cap(tree, monkeypatch)

    home = tree.home("uk")

    assert "3 фрагменти знову розміщуються за їхніми конспектами" in home
    assert "placed again" not in home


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


def _vectored(tree: Tree, vector: list[float], name: str) -> int:
    section = _section(tree.conn, name)
    digest = tree.conn.execute(  # type: ignore[attr-defined]
        "SELECT content_hash FROM sections WHERE id = ?", (section,)
    ).fetchone()[0]
    with tree.conn:  # type: ignore[attr-defined]
        upsert_vector(tree.conn, digest, "emb", vector)  # type: ignore[arg-type]
    return section


def _stored_tree_with_strays(tree: Tree) -> tuple[int, int]:
    """A tree stored by older code: briefs current, nothing ever measured.

    Topic A holds four sections of one subject and two that belong to B; no
    baseline and no misfit row exist, as in a tree built before they did.
    """
    with tree.conn:  # type: ignore[attr-defined]
        for name, kind, role in (
            ("emb", "embedding", None),
            ("judge", "text", "judge"),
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
                        "params": {} if role else {"dims": 4},
                        "price": {"input": 3.0, "output": 15.0}
                        if role
                        else None,
                    }
                ),
                None,
                "t",
            )
    a = [_vectored(tree, [1.0, 0, 0, 0], f"a{i}.md") for i in range(4)]
    a += [_vectored(tree, [0, 1.0, 0, 0], f"m{i}.md") for i in range(2)]
    b = [_vectored(tree, [0, 1.0, 0, 0], f"b{i}.md") for i in range(4)]
    with tree.conn:  # type: ignore[attr-defined]
        node_a = cluster_store.add_leaf_node(
            tree.conn,  # type: ignore[arg-type]
            TREE,
            [(s, False, None) for s in a],
        )
        node_b = cluster_store.add_leaf_node(
            tree.conn,  # type: ignore[arg-type]
            TREE,
            [(s, False, None) for s in b],
        )
    tree.nodes += [node_a, node_b]
    _, template = resolve_prompt(tree.conn, "brief")  # type: ignore[arg-type]
    tree.write_briefs(template_hash(template))
    return node_a, node_b


def test_a_stored_trees_owed_section_moves_are_announced(tree: Tree) -> None:
    _stored_tree_with_strays(tree)

    home = tree.home()

    assert "2 sections move to a topic that fits them better" in home
    # the judge reads each of the 2 topics (4 calls at least, as every verdict
    # may be none); at most a full panel, and a leaf brief tried three times
    assert "between 4 and 12 model calls" in home
    # tokens this small price alike at both ends: one figure, not a range
    assert "billed about &lt;$0.01." in home
    assert "up to" not in home


def test_health_names_the_owed_moves_in_the_brief_line(tree: Tree) -> None:
    _stored_tree_with_strays(tree)
    report.refresh(tree.client.app.state.db, TREE)  # type: ignore[attr-defined]

    health = tree.health()

    assert "2 sections move to a topic that fits them better" in health
    assert (
        "Every topic has a brief that holds; the next sync moves 2 sections"
        in health
    )


def test_the_owed_moves_read_in_ukrainian(tree: Tree) -> None:
    _stored_tree_with_strays(tree)
    report.refresh(tree.client.app.state.db, TREE)  # type: ignore[attr-defined]

    home = tree.home("uk")
    health = tree.health()

    assert "2 фрагменти переходять до теми, яка їм краще підходить" in home
    assert "від 4 до 12 викликів моделі" in home
    assert (
        "Кожна тема має чинний опис; наступне оновлення перенесе 2 фрагменти"
        in health
    )


def test_once_the_moves_are_made_and_measured_nothing_is_announced(
    tree: Tree,
) -> None:
    node_a, _ = _stored_tree_with_strays(tree)
    assert upgrade.plan(tree.conn, TREE).owed == 2  # type: ignore[arg-type]
    with tree.conn:  # type: ignore[attr-defined]
        repair.migrate(tree.conn, TREE, node_a, "emb")  # type: ignore[arg-type]
        monitor.refresh(
            tree.conn,  # type: ignore[arg-type]
            TREE,
            "emb",
            repair.leaves(tree.conn, TREE),  # type: ignore[arg-type]
        )
        monitor.capture_baseline(tree.conn, TREE, 0.0)  # type: ignore[arg-type]

    assert 'id="rewrite"' not in tree.home()
    assert not upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]


def test_a_price_range_shows_both_ends_when_they_differ(tree: Tree) -> None:
    _stored_tree_with_strays(tree)
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "UPDATE briefs SET input_tokens = 2000000, output_tokens = 100000"
        )

    plan = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]
    home = tree.home()

    assert plan.usd_low is not None and plan.usd is not None
    assert plan.usd_low < plan.usd
    low, high = f"${plan.usd_low:,.2f}", f"${plan.usd:,.2f}"
    assert f"billed about {low}\u2013{high}" in home


def test_a_range_with_a_sub_cent_low_end_reads_up_to_its_high_end(
    tree: Tree,
) -> None:
    _stored_tree_with_strays(tree)
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "UPDATE briefs SET input_tokens = 300, output_tokens = 15"
        )

    plan = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]
    home = tree.home()

    assert plan.usd_low is not None and plan.usd is not None
    assert f"billed up to ${plan.usd:,.2f}" in home
    assert "&lt;$0.01\u2013" not in home


def test_a_sub_cent_low_end_reads_up_to_in_ukrainian(tree: Tree) -> None:
    _stored_tree_with_strays(tree)
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "UPDATE briefs SET input_tokens = 300, output_tokens = 15"
        )

    plan = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]
    home = tree.home("uk")

    assert plan.usd is not None
    assert f"до сплати не більше ${plan.usd:,.2f}" in home
    assert "близько &lt;$0.01" not in home and "up to" not in home
    assert "до сплати до" not in home


def _asked(tree: Tree) -> bool:
    """Whether the keeper has been asked for the tree's answer (it is stopped
    here, so it only keeps the ask)."""
    keeper = upgrade.keeper(tree.client.app.state.db)  # type: ignore[attr-defined]
    assert keeper is not None
    return keeper.working(TREE)


def test_home_says_checking_and_works_nothing_out_until_the_worker_has(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stored_tree_with_strays(tree)

    def never(*args: object, **kwargs: object) -> repair.Owed:
        raise AssertionError("a page worked the owed moves out")

    monkeypatch.setattr(repair, "owed_moves", never)

    first = tree.client.get(f"/ui?tree={TREE}").text
    second = tree.client.get(f"/ui?tree={TREE}").text
    health = tree.client.get(f"/ui/trees/{TREE}/triage").text

    for page in (first, second, health):
        assert "Checking what the next sync rewrites..." in page
        assert "model calls" not in page
        assert "move to a topic that fits" not in page
    assert 'data-reload="3000"' in first
    assert _asked(tree)


def test_the_checking_card_reads_in_ukrainian(tree: Tree) -> None:
    _stored_tree_with_strays(tree)
    tree.client.cookies.set("hrono_lang", "uk")

    home = tree.client.get(f"/ui?tree={TREE}").text

    assert "Перевіряємо, що перепише наступне оновлення..." in home


def test_the_kept_answer_is_shown_without_working_anything_out(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stored_tree_with_strays(tree)
    tree.worked_out()

    def never(*args: object, **kwargs: object) -> repair.Owed:
        raise AssertionError("a page worked the owed moves out")

    monkeypatch.setattr(repair, "owed_moves", never)

    home = tree.client.get(f"/ui?tree={TREE}").text

    assert "2 sections move to a topic that fits them better" in home
    assert "Checking what" not in home
    assert not _asked(tree)


def test_a_changed_tree_never_shows_the_old_answer(tree: Tree) -> None:
    node_a, _ = _stored_tree_with_strays(tree)
    tree.worked_out()
    assert "2 sections move" in tree.client.get(f"/ui?tree={TREE}").text
    with tree.conn:  # type: ignore[attr-defined]
        repair.migrate(tree.conn, TREE, node_a, "emb")  # type: ignore[arg-type]

    after = tree.client.get(f"/ui?tree={TREE}").text

    assert "2 sections move" not in after
    assert "Checking what the next sync rewrites..." in after
    assert upgrade.stored(tree.conn, TREE) is None  # type: ignore[arg-type]
    tree.worked_out()
    assert upgrade.stored(tree.conn, TREE) is not None  # type: ignore[arg-type]


def test_a_changed_prompt_or_model_is_not_answered_with_the_old_figures(
    tree: Tree,
) -> None:
    tree.write_briefs("an-older-prompt")
    tree.worked_out()
    assert "3 briefs were written by an older prompt" in tree.home()
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "UPDATE registry SET updated_at = 'later' "
            "WHERE collection = 'models' AND name = 'brief'"
        )

    assert upgrade.stored(tree.conn, TREE) is None  # type: ignore[arg-type]


def test_the_start_asks_for_every_tree_that_has_no_answer(tree: Tree) -> None:
    db = tree.client.app.state.db  # type: ignore[attr-defined]
    tree.worked_out()

    upgrade.ensure_all(db)
    assert not _asked(tree)  # kept: nothing to work out

    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute("DELETE FROM tree_upgrade")  # type: ignore[attr-defined]
    upgrade.ensure_all(db)
    assert _asked(tree)


def test_the_keeper_fills_in_what_home_said_it_was_checking(
    working_tree: Tree,
) -> None:
    tree = working_tree
    _stored_tree_with_strays(tree)

    first = tree.client.get(f"/ui?tree={TREE}").text
    assert "Checking what the next sync rewrites..." in first

    deadline = time.monotonic() + 20
    home = first
    while "Checking what" in home and time.monotonic() < deadline:
        time.sleep(0.05)
        home = tree.client.get(f"/ui?tree={TREE}").text

    assert "2 sections move to a topic that fits them better" in home
    health = tree.client.get(f"/ui/trees/{TREE}/triage").text
    assert "2 sections move to a topic that fits them better" in health


def _run(tree: Tree, status: str, on: str = TREE) -> None:
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "INSERT INTO jobs (id, tree, op, scope, status, created_at, "
            "updated_at) VALUES (?, ?, 'sync-tree', '{}', ?, 't', 't')",
            (f"run-{on}-{status}", on, status),
        )


@pytest.mark.parametrize("status", ["pending", "running"])
def test_a_page_asks_nothing_while_a_run_writes(
    tree: Tree, status: str
) -> None:
    # every ledger row or vector a sync writes changes the tree's state, so an
    # answer worked out mid-run is stale at once: a Home tab reloading every
    # 3 s kept the keeper busy for the whole sync (a core, webERP copy)
    _stored_tree_with_strays(tree)
    _run(tree, status, on="another")

    home = tree.client.get(f"/ui?tree={TREE}").text
    tree.client.get(f"/ui/trees/{TREE}/triage")

    assert "Checking what the next sync rewrites..." in home
    assert not _asked(tree)


def test_home_follows_the_trees_own_run_instead_of_reloading(
    tree: Tree,
) -> None:
    _stored_tree_with_strays(tree)
    _run(tree, "running")

    home = tree.client.get(f"/ui?tree={TREE}").text

    assert "Checking what the next sync rewrites..." in home
    assert "data-reload=" not in home  # the run's end reloads the page


def _parent(tree: Tree, node_a: int, node_b: int) -> int:
    """A parent over the two topics, its brief current."""
    with tree.conn:  # type: ignore[attr-defined]
        top = int(
            tree.conn.execute(  # type: ignore[attr-defined]
                "INSERT INTO nodes(tree, level, label, created_at) "
                "VALUES (?, 1, -1, 'x')",
                (TREE,),
            ).lastrowid
        )
        for child in (node_a, node_b):
            cluster_store.add_child(
                tree.conn,  # type: ignore[arg-type]
                top,
                child,
                attached=False,
                similarity=None,
            )
        _, template = resolve_prompt(tree.conn, "brief-upper")  # type: ignore[arg-type]
        briefs.upsert(
            tree.conn,  # type: ignore[arg-type]
            top,
            "A summary of the parent.",
            model_name="brief-upper",
            prompt_name="brief-upper",
            prompt_hash=template_hash(template),
            member_signature="sig",
            input_tokens=1,
            output_tokens=1,
        )
    return top


def _insights(tree: Tree, *, on: bool = True) -> None:
    config = json.dumps({"name": TREE, "sources": [], "insights": on})
    with tree.conn:  # type: ignore[attr-defined]
        registry_store.insert(
            tree.conn,  # type: ignore[arg-type]
            "trees",
            TREE,
            config,
            None,
            "t",
        )
        registry_store.insert(
            tree.conn,  # type: ignore[arg-type]
            "models",
            "insights",
            json.dumps(
                {
                    "name": "insights",
                    "kind": "text",
                    "connection": "local",
                    "model": "m",
                    "role": "insights",
                    "params": {},
                    "price": {"input": 3.0, "output": 15.0},
                }
            ),
            None,
            "t",
        )


def test_the_plan_counts_the_insights_calls_the_moves_cause(
    tree: Tree,
) -> None:
    node_a, node_b = _stored_tree_with_strays(tree)
    _parent(tree, node_a, node_b)
    without = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]
    _insights(tree)

    plan = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]

    # the moves rewrite both topics and the parent over them: one pass on the
    # parent, a review and a call that writes its findings in
    assert plan.owed == 2
    assert plan.calls == without.calls + upgrade.INSIGHTS_CALLS
    assert plan.calls_low == without.calls_low
    assert plan.usd is not None and without.usd is not None
    assert plan.usd > without.usd
    assert plan.tokens is not None and without.tokens is not None
    assert plan.tokens["input"] > without.tokens["input"]


def test_a_tree_with_insights_off_is_counted_as_before(tree: Tree) -> None:
    node_a, node_b = _stored_tree_with_strays(tree)
    _parent(tree, node_a, node_b)
    before = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]
    _insights(tree, on=False)

    assert upgrade.plan(tree.conn, TREE) == before  # type: ignore[arg-type]


def test_an_older_brief_on_an_insights_tree_counts_the_passes_too(
    tree: Tree,
) -> None:
    node_a, node_b = _stored_tree_with_strays(tree)
    top = _parent(tree, node_a, node_b)
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "UPDATE briefs SET prompt_hash = 'an-older-prompt' "
            "WHERE node_id = ?",
            (node_a,),
        )
    without = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]
    _insights(tree)

    plan = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]

    assert plan.older and top
    assert plan.calls == without.calls + upgrade.INSIGHTS_CALLS


def test_an_older_brief_and_an_owed_move_are_one_notice(tree: Tree) -> None:
    node_a, node_b = _stored_tree_with_strays(tree)
    only_moves = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "UPDATE briefs SET prompt_hash = 'an-older-prompt' "
            "WHERE node_id = ?",
            (tree.nodes[0],),
        )

    both = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]
    home = tree.home()

    assert len(both.older) == 1 and both.owed == 2
    assert home.count('id="rewrite"') == 1
    assert "1 brief was written by an older prompt" in home
    assert "2 sections move to a topic that fits them better" in home
    # the older brief is one call at both ends; the moves keep their range
    assert both.calls_low == (only_moves.calls_low or 0) + 1
    assert both.calls == only_moves.calls + 1
    assert home.count("model calls") == 1
    assert "/triage?tree=default#rewrite" in home


def test_a_topic_both_older_and_touched_by_a_move_is_written_once(
    tree: Tree,
) -> None:
    node_a, node_b = _stored_tree_with_strays(tree)
    only_moves = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]
    with tree.conn:  # type: ignore[attr-defined]
        tree.conn.execute(  # type: ignore[attr-defined]
            "UPDATE briefs SET prompt_hash = 'an-older-prompt' "
            "WHERE node_id = ?",
            (node_a,),
        )

    both = upgrade.plan(tree.conn, TREE)  # type: ignore[arg-type]

    assert len(both.older) == 1
    # topic A is older and touched: its brief is one call certain, and the
    # three tries the moves allow it are not counted on top
    assert both.calls == only_moves.calls - 3 + 1
    assert both.calls_low == (only_moves.calls_low or 0) + 1


def test_a_notice_of_moves_alone_links_nowhere(tree: Tree) -> None:
    _stored_tree_with_strays(tree)

    home = tree.home()
    health = tree.health()

    assert "2 sections move to a topic that fits them better" in home
    assert "See which briefs" not in home
    assert "/triage?tree=default#rewrite" not in home
    assert 'id="rewrite"' in health  # Health still says it


def test_a_freshly_built_tree_announces_nothing(tree: Tree) -> None:
    node_a, _ = _stored_tree_with_strays(tree)
    with tree.conn:  # type: ignore[attr-defined]
        repair.migrate(tree.conn, TREE, node_a, "emb")  # type: ignore[arg-type]
        monitor.refresh(
            tree.conn,  # type: ignore[arg-type]
            TREE,
            "emb",
            repair.leaves(tree.conn, TREE),  # type: ignore[arg-type]
        )
        monitor.capture_baseline(tree.conn, TREE, 0.0)  # type: ignore[arg-type]

    assert 'id="rewrite"' not in tree.home()
    assert 'id="rewrite"' not in tree.health()
