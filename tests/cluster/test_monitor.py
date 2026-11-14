"""The misfit-rate monitor — exact rate, incremental, baseline-relative."""

from collections.abc import Iterator

import pytest

from hrono.cluster import monitor
from hrono.cluster import store as cluster_store
from hrono.cluster.blend import path_body, register_path_bodies
from hrono.db.database import Database
from hrono.embed.store import upsert_vector
from hrono.ingest.identity import Address, content_hash
from hrono.ingest.store import insert_section, upsert_content
from hrono.jobs.model import Job
from hrono.jobs.ops import JobContext
from hrono.registry import store as registry_store

MODEL = "emb"
DIMS = 4
PATH = "src/x.py"
TREE = "default"


def unit(i: int) -> list[float]:
    v = [0.0] * DIMS
    v[i] = 1.0
    return v


def add_section(conn: object, body: bytes, vec: list[float]) -> int:
    digest = content_hash(body)
    upsert_content(conn, digest, body)  # type: ignore[arg-type]
    upsert_vector(conn, digest, MODEL, vec)  # type: ignore[arg-type]
    return insert_section(
        conn,  # type: ignore[arg-type]
        source="repo",
        address=Address("git", "ex/repo", PATH, "v1"),
        start=0,
        end=len(body),
        content_hash=digest,
        ordinal=0,
    )


def make_node(conn: object, topic: int, extra: list[int]) -> int:
    """A cluster of ``topic`` members plus one member per ``extra`` vector."""
    members = [
        add_section(conn, f"t{topic}-{i}\n".encode(), unit(topic))
        for i in range(3)
    ]
    for j, v in enumerate(extra):
        members.append(add_section(conn, f"t{topic}-x{j}\n".encode(), unit(v)))
    return cluster_store.add_leaf_node(
        conn, TREE, [(s, False, None) for s in members]
    )


@pytest.fixture
def db(tmp_path: object) -> Iterator[Database]:
    database = Database.at(tmp_path / "hrono.db")
    with database.connect() as conn, conn:
        register_path_bodies(conn, [PATH])
        upsert_vector(conn, content_hash(path_body(PATH)), MODEL, unit(2))
        registry_store.insert(
            conn,
            "models",
            MODEL,
            '{"name":"emb","kind":"embedding","connection":null,'
            '"model":"fake","params":{"dims":4}}',
            None,
            "t",
        )
    yield database
    database.close()


def _job(dirty: list[int] | None = None) -> Job:
    return Job(
        id="mon",
        parent_id=None,
        tree=TREE,
        op="monitor",
        scope={"dirty": dirty or []},
        status="running",
        error=None,
        created_at="t",
        updated_at="t",
    )


def test_exact_misfit_rate_global_and_per_cluster(db: Database) -> None:
    with db.connect() as conn, conn:
        # A is topic 0 but carries one topic-1 member (a planted misfit)
        node_a = make_node(conn, topic=0, extra=[1])
        node_b = make_node(conn, topic=1, extra=[])
    with db.connect() as conn, conn:
        monitor.refresh(conn, TREE, MODEL, [node_a, node_b])
    with db.connect() as conn:
        # A: 1 misfit of 4 members; B: 0 of 3; global 1/7
        assert monitor.cluster_rate(conn, TREE, node_a) == pytest.approx(1 / 4)
        assert monitor.cluster_rate(conn, TREE, node_b) == 0.0
        assert monitor.global_rate(conn, TREE) == pytest.approx(1 / 7)


def test_refresh_is_incremental(db: Database) -> None:
    with db.connect() as conn, conn:
        node_a = make_node(conn, topic=0, extra=[])
        node_b = make_node(conn, topic=1, extra=[])
        monitor.refresh(conn, TREE, MODEL, [node_a, node_b])
    # both clean now; make B misfit-heavy but only refresh A
    with db.connect() as conn, conn:
        stray = add_section(conn, b"stray topic 0 in b\n", unit(0))
        cluster_store.add_member(
            conn, node_b, stray, forced=False, similarity=None
        )
        monitor.refresh(conn, TREE, MODEL, [node_a])
    with db.connect() as conn:
        # B was NOT re-checked, so its stored count stays stale (still 0/3)
        assert monitor.cluster_rate(conn, TREE, node_b) == 0.0
    # refreshing B now picks up the misfit
    with db.connect() as conn, conn:
        monitor.refresh(conn, TREE, MODEL, [node_b])
    with db.connect() as conn:
        assert monitor.cluster_rate(conn, TREE, node_b) > 0.0


def test_sample_is_deterministic_and_bounded() -> None:
    nodes = [10, 20, 30, 40, 50]
    first = monitor.sample(nodes, exclude=[20], k=2, seed=7)
    assert first == monitor.sample(nodes, exclude=[20], k=2, seed=7)
    assert len(first) == 2
    assert 20 not in first  # excluded (dirty) never sampled
    assert set(monitor.sample(nodes, [], k=99, seed=0)) == set(nodes)  # bounded


def test_first_monitor_captures_baseline(db: Database) -> None:
    with db.connect() as conn, conn:
        make_node(conn, topic=0, extra=[1])  # one planted misfit
        make_node(conn, topic=1, extra=[])
    monitor.monitor(_job(), JobContext(db))
    with db.connect() as conn:
        base = monitor.baseline(conn, TREE)
        assert base is not None
        assert base == pytest.approx(monitor.global_rate(conn, TREE))
        assert base > 0.0


def forced_node(
    conn: object, topic: int, pioneer_topic: int, size: int = 6
) -> tuple[int, int]:
    """A ``topic`` cluster carrying one force-assigned alien member."""
    members = [
        add_section(conn, f"t{topic}-{i}\n".encode(), unit(topic))
        for i in range(size)
    ]
    pioneer = add_section(
        conn, b"docs/unrelated-cooking-notes.md\n", unit(pioneer_topic)
    )
    node_id = cluster_store.add_leaf_node(
        conn,
        TREE,
        [(s, False, None) for s in members] + [(pioneer, True, 0.281)],
    )
    return node_id, pioneer


def test_a_forced_member_below_tau_is_a_misfit(db: Database) -> None:
    # a force-assigned chunk is attached to its NEAREST centroid by
    # construction, so `best_other > own` can never see it however alien it is.
    with db.connect() as conn, conn:
        node, _pioneer = forced_node(conn, topic=0, pioneer_topic=3)
        elsewhere = make_node(conn, topic=1, extra=[])
        monitor.refresh(conn, TREE, MODEL, [node, elsewhere])

    with db.connect() as conn:
        assert monitor.cluster_rate(conn, TREE, node) == pytest.approx(1 / 7)


def test_the_same_member_unforced_is_not_a_misfit(db: Database) -> None:
    # the control: identical vectors, identical geometry, flag off. It is the
    # FLAG that is read, not the similarity — the unforced twin is nearest to
    # this cluster too, so the `best_other > own` rule still says nothing.
    with db.connect() as conn, conn:
        members = [
            add_section(conn, f"t0-{i}\n".encode(), unit(0)) for i in range(6)
        ]
        twin = add_section(conn, b"docs/unrelated-cooking-notes.md\n", unit(3))
        node = cluster_store.add_leaf_node(
            conn, TREE, [(s, False, None) for s in [*members, twin]]
        )
        elsewhere = make_node(conn, topic=1, extra=[])
        monitor.refresh(conn, TREE, MODEL, [node, elsewhere])

    with db.connect() as conn:
        assert monitor.cluster_rate(conn, TREE, node) == 0.0


def test_a_forced_member_that_actually_fits_is_not_a_misfit(
    db: Database,
) -> None:
    # forcing is not guilt: a member forced into a cluster it sits at or above
    # TAU of has nothing to correct, and must not inflate the rate for ever.
    with db.connect() as conn, conn:
        members = [
            add_section(conn, f"t0-{i}\n".encode(), unit(0)) for i in range(6)
        ]
        close = add_section(conn, b"on topic after all\n", unit(0))
        node = cluster_store.add_leaf_node(
            conn,
            TREE,
            [(s, False, None) for s in members] + [(close, True, 0.99)],
        )
        monitor.refresh(conn, TREE, MODEL, [node])

    with db.connect() as conn:
        assert monitor.cluster_rate(conn, TREE, node) == 0.0


def test_the_sample_prefers_clusters_holding_a_forced_member() -> None:
    nodes = [10, 20, 30, 40, 50]
    picked = monitor.sample(nodes, exclude=[], k=2, seed=0, prefer=[50])
    assert picked[0] == 50  # jumps the round-robin, which would start at 10
    assert len(picked) == 2
    # still deterministic, still bounded, still never a dirty cluster
    assert picked == monitor.sample(nodes, [], k=2, seed=0, prefer=[50])
    assert 20 not in monitor.sample(nodes, [20], k=4, seed=0, prefer=[20])


def test_the_monitor_reports_the_rate_and_whether_it_moved(
    db: Database,
) -> None:
    # what an operator acts on is the MOVE against the baseline, not the
    # bare number — a fresh tree's rate is nonzero by nature.
    with db.connect() as conn, conn:
        make_node(conn, topic=0, extra=[1])
        make_node(conn, topic=1, extra=[])

    first = monitor.monitor(_job(), JobContext(db))

    assert first["measured"] > 0
    assert first["rate"] == first["baseline"]  # the first run IS the baseline
    assert first["above_baseline"] is False


def test_the_preferred_slice_rotates_with_the_batch() -> None:
    # taking the preferred clusters in sorted id order would starve every
    # holder past the thirty-second FOR EVER once a corpus has more forced
    # holders than SAMPLE_SIZE — the same lowest ids re-checked on every batch,
    # whatever the clock says.
    holders = list(range(1, 50))
    nodes = list(range(1, 200))

    # the window advances one holder per batch, so covering a pool of P with a
    # window of k takes P - k + 1 batches — a BOUND, derived rather than tuned.
    batches = len(holders) - 32 + 1
    picks = [
        monitor.sample(nodes, [], k=32, seed=seed, prefer=holders)
        for seed in range(batches)
    ]

    assert len(set(picks)) > 1  # the clock actually moves it
    covered = {node for pick in picks for node in pick if node in holders}
    assert covered == set(holders)  # no holder starves

    # and it really is bounded: one batch short leaves someone out
    short = {node for pick in picks[:-1] for node in pick if node in holders}
    assert short != set(holders)


def test_rotation_is_still_deterministic_and_bounded() -> None:
    holders = list(range(1, 50))
    nodes = list(range(1, 200))

    first = monitor.sample(nodes, [], k=32, seed=7, prefer=holders)

    assert first == monitor.sample(nodes, [], k=32, seed=7, prefer=holders)
    assert len(first) == 32
    assert set(first) <= set(nodes)


def test_a_small_preferred_pool_is_taken_whole() -> None:
    # below the cap there is nothing to rotate: every holder is checked every
    # batch, and that must not change.
    nodes = list(range(1, 200))

    for seed in range(3):
        picked = monitor.sample(nodes, [], k=32, seed=seed, prefer=[5, 9])
        assert set(picked) >= {5, 9}


def test_the_nearest_other_topic_skips_its_own_and_the_first_wins_a_tie() -> (
    None
):
    import numpy as np

    names = [7, 3, 9]
    matrix = np.array([[0.0, 1.0], [1.0, 0.0], [1.0, 0.0]])

    # topic 3 is the vector's own: the tie between 3 and 9 goes to 9, not 7
    assert monitor._nearest_other([1.0, 0.0], names, matrix, 3) == (9, 1.0)
    assert monitor._nearest_other([1.0, 0.0], names, matrix, 99) == (3, 1.0)
    assert monitor._nearest_other([1.0, 0.0], [3], matrix[:1], 3) == (
        None,
        -1.0,
    )
