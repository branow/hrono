"""The estimate counts every stage, from this tree's ledger or shipped ratios.

The synthetic ledgers are small and fast; the real ones (the flask, webERP
and threads runs, read through a copy) are skipped where they are not kept.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from hrono.crypto.cipher import Cipher
from hrono.crypto.masterkey import reconcile
from hrono.onboarding import estimate, rates
from hrono.registry import store as registry_store
from hrono.registry.collections import COLLECTIONS
from hrono.registry.seeding import seed_defaults
from hrono.usage import rollup

KEY = Fernet.generate_key()
PRICE = {"input": 1.0, "output": 2.0, "cache_read": 0.5, "cache_write": 3.0}


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    from hrono.db.database import open_database

    db = open_database(tmp_path / "hrono.db")
    record = reconcile(db, KEY)
    seed_defaults(db, Cipher.from_key(KEY, record.key_id), COLLECTIONS)
    db.execute("PRAGMA foreign_keys = OFF")
    registry_store.insert(
        db,
        "connections",
        "c",
        json.dumps({"name": "c", "provider": "claude-code", "auth": {}}),
        None,
        "t",
    )
    for role in ("condense", "brief", "brief-upper", "judge", "insights"):
        registry_store.insert(
            db,
            "models",
            role,
            json.dumps(
                {
                    "name": role,
                    "kind": "text",
                    "connection": "c",
                    "role": role,
                    "model": "m",
                    "price": PRICE,
                }
            ),
            None,
            "t",
        )
    yield db
    db.close()


def _tree(conn: sqlite3.Connection, name: str, **config: object) -> None:
    registry_store.insert(
        conn,
        "trees",
        name,
        json.dumps({"name": name, "sources": [], **config}),
        None,
        "t",
    )


def _ledger(conn: sqlite3.Connection, tree: str, calls: dict[str, int]) -> None:
    """100 sections in 5 topics under 1 root, and the calls that made them."""
    conn.execute(
        "INSERT INTO jobs (id, tree, op, scope, status, created_at, "
        "updated_at) VALUES ('j', ?, 'maintain', '{}', 'succeeded', "
        "'t', 't')",
        (tree,),
    )
    for level, count in ((0, 5), (1, 1)):
        for label in range(count):
            conn.execute(
                "INSERT INTO nodes (tree, level, label, created_at) "
                "VALUES (?, ?, ?, 't')",
                (tree, level, label),
            )
    first = conn.execute(
        "SELECT MIN(id) FROM nodes WHERE tree = ?", (tree,)
    ).fetchone()[0]
    for section in range(100):
        conn.execute(
            "INSERT INTO node_members (node_id, section_id, attached, "
            "created_at) VALUES (?, ?, 1, 't')",
            (first + section % 5, section),
        )
    for role, count in calls.items():
        for _ in range(count):
            conn.execute(
                "INSERT INTO llm_calls (job_id, run_id, model, role, "
                "provider, upstream_model, input_tokens, output_tokens, "
                "cache_read_tokens, cache_creation_tokens, duration_ms, ok, "
                "created_at) VALUES ('j', 'j', ?, ?, 'claude-code', 'm', 10, "
                "1000, 5000, 2000, 10000, 1, 't')",
                (role, role),
            )


CUT = estimate.Cut(files=9, sections=100, bytes=100 * 3500)
BUILT = {"condense": 20, "brief": 10, "brief-upper": 1}


def test_a_tree_with_a_ledger_is_counted_from_it(
    conn: sqlite3.Connection,
) -> None:
    _tree(conn, "t")
    _ledger(conn, "t", BUILT)

    made = estimate.estimate(conn, CUT, width=4, tree="t")

    by = {s.role: s for s in made.stages}
    assert (by["condense"].calls, by["brief"].calls) == (20, 10)  # 2 a leaf
    assert by["brief-upper"].calls == 1
    assert made.origin == estimate.LEDGER
    assert made.asks == 2.0
    # a call bills what the ledger's calls billed: 10 + 5000 + 2000 in
    assert by["brief"].input == 10 * 7010
    low, high = made.subscription_range  # type: ignore[misc]
    assert low == pytest.approx(made.subscription * 0.8, rel=1e-3)  # type: ignore[operator]
    assert high == pytest.approx(made.subscription * 1.2, rel=1e-3)  # type: ignore[operator]


def test_a_swept_job_takes_its_ledger_with_it(
    conn: sqlite3.Connection,
) -> None:
    _tree(conn, "t")
    _ledger(conn, "t", BUILT)
    conn.execute("DELETE FROM jobs")  # the 30-day sweep: calls lose their job

    # which job made a call is gone, so the calls cannot be told from a sync's
    assert estimate.estimate(conn, CUT, width=4, tree="t").origin == (
        estimate.PLAIN
    )


def test_syncs_in_the_ledger_do_not_raise_the_estimate(
    conn: sqlite3.Connection,
) -> None:
    _tree(conn, "t")
    _ledger(conn, "t", BUILT)
    built = estimate.estimate(conn, CUT, width=4, tree="t")
    for n in range(3):  # three syncs, each calling the same roles again
        conn.execute(
            "INSERT INTO jobs (id, tree, op, scope, status, created_at, "
            "updated_at) VALUES (?, 't', 'sync', '{}', 'succeeded', 't', 't')",
            (f"s{n}",),
        )
        for role, count in BUILT.items():
            for _ in range(count):
                conn.execute(
                    "INSERT INTO llm_calls (job_id, run_id, model, role, "
                    "provider, upstream_model, input_tokens, output_tokens, "
                    "cache_read_tokens, cache_creation_tokens, duration_ms, "
                    "ok, created_at) VALUES (?, ?, ?, ?, 'claude-code', 'm', "
                    "10, 1000, 5000, 2000, 10000, 1, 't')",
                    (f"s{n}", f"s{n}", role, role),
                )

    after = estimate.estimate(conn, CUT, width=4, tree="t")

    assert after.origin == estimate.LEDGER
    assert after.calls == built.calls
    assert after.subscription == built.subscription


def test_a_tree_without_one_uses_the_shipped_ratios(
    conn: sqlite3.Connection,
) -> None:
    _tree(conn, "t")
    low, high = rates.shipped(False)

    made = estimate.estimate(conn, CUT, width=4, tree="t")

    assert made.origin == estimate.PLAIN
    by = {s.role: s for s in made.stages}
    assert by["brief"].calls == round(100 / high.sections_per_leaf)
    assert "requests and streamlink" in made.basis


def test_lookups_ask_more_and_say_so(conn: sqlite3.Connection) -> None:
    _tree(conn, "plain")
    _tree(conn, "looking", lookups=True)

    plain = estimate.estimate(conn, CUT, width=4, tree="plain")
    looking = estimate.estimate(conn, CUT, width=4, tree="looking")

    assert looking.origin == estimate.LOOKUPS
    assert looking.calls > plain.calls
    assert looking.subscription > 2 * plain.subscription  # type: ignore[operator]


def test_insights_are_a_stage_only_when_the_tree_has_them_on(
    conn: sqlite3.Connection,
) -> None:
    _tree(conn, "off")
    _tree(conn, "on", insights=True, lookups=True)

    off = estimate.estimate(conn, CUT, width=4, tree="off")
    on = estimate.estimate(conn, CUT, width=4, tree="on")

    assert "insights" not in {s.role for s in off.stages}
    assert "insights" in {s.role for s in on.stages}


def test_a_sync_judges_and_briefs_again_at_its_high_end(
    conn: sqlite3.Connection,
) -> None:
    _tree(conn, "t")
    _ledger(conn, "t", BUILT)

    made = estimate.sync(conn, "t", 40, width=4)

    by = {s.role: s for s in made.stages}
    assert made.kind == "sync"
    assert made.rewrites == 5
    assert by["judge"].calls > 0  # the high end judges the 5 topics
    low, high = made.subscription_range  # type: ignore[misc]
    assert high > 1.5 * low
    # more than 40 new sections of a tree of their own: briefs again
    assert by["brief"].calls > 40 / 20 * 2


def test_a_sync_of_nothing_new_is_expected_to_make_no_call(
    conn: sqlite3.Connection,
) -> None:
    _tree(conn, "t")
    _ledger(conn, "t", BUILT)

    quiet = estimate.sync(conn, "t", 0, width=4)
    placed = estimate.sync(conn, "t", 40, width=4)

    # the likely figure is the quiet sync; no leaf brief hides in the low end
    assert quiet.calls == 0
    assert quiet.subscription == 0
    low, high = quiet.subscription_range  # type: ignore[misc]
    assert low == high == 0  # nothing is placed, so nothing is judged again
    assert quiet.rewrites == 0
    assert "high end" not in quiet.basis
    assert placed.calls > 0 and "the high end counts" in placed.basis


# ---------------------------------------------------------- real ledgers

WEBERP = Path.home() / "hrono-weberp/db/snap-842d073.db"
BENCH = Path.home() / "hrono-bench/db/hrono.db"


def _copy(path: Path) -> sqlite3.Connection:
    """A read-only look at a stored real tree, through a copy in memory."""
    source = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    held = sqlite3.connect(":memory:")
    source.backup(held)
    source.close()
    held.row_factory = sqlite3.Row
    return held


def _cost(conn: sqlite3.Connection, tree: str) -> float:
    total = rollup.total(conn, rollup.Filter(tree=tree))
    assert total is not None
    return float(total["cost"]["subscription_estimate"]["usd"])  # type: ignore[index]


@pytest.mark.slow
@pytest.mark.skipif(not WEBERP.exists(), reason="the webERP run is not kept")
def test_the_weberp_build_estimate_holds_what_it_cost() -> None:
    conn = _copy(WEBERP)
    real = _cost(conn, "weberp")  # $60.27, the README's $60.28
    found = estimate.Cut(962, 2003, 2003 * 3500)

    own = estimate.estimate(conn, found, 4, tree="weberp")
    # as if the tree had no ledger; the probes that name a model's id stay
    conn.execute("DELETE FROM llm_calls WHERE role != 'validate'")
    shipped = estimate.estimate(conn, found, 4, tree="weberp")

    assert own.origin == estimate.LEDGER and shipped.origin == estimate.LOOKUPS
    for made in (own, shipped):
        low, high = made.subscription_range  # type: ignore[misc]
        assert low <= real <= high, (made.origin, low, high, real)


@pytest.mark.slow
@pytest.mark.skipif(not WEBERP.exists(), reason="the webERP run is not kept")
def test_the_threads_sync_estimate_holds_what_it_cost() -> None:
    conn = _copy(WEBERP)

    made = estimate.sync(conn, "weberp", 974, 4)  # 974 sections of threads

    low, high = made.subscription_range  # type: ignore[misc]
    assert low <= 80.55 <= high, (low, high)  # README: $80.55 by usage


@pytest.mark.slow
@pytest.mark.skipif(not BENCH.exists(), reason="the bench run is not kept")
def test_shipped_ratios_hold_the_flask_bench_build() -> None:
    conn = _copy(BENCH)
    real = _cost(conn, "flask")
    found = estimate.Cut(0, 290, 290 * 3500)  # flask was not one of the two

    made = estimate.estimate(conn, found, 4)  # no tree: no ledger

    low, high = made.subscription_range  # type: ignore[misc]
    assert low <= real <= high, (low, high, real)


STEPS = Path.home() / "hrono-incremental/db"


@pytest.mark.slow
@pytest.mark.skipif(
    not (STEPS / "step-18.db").exists(), reason="the streamlink steps are gone"
)
def test_a_synced_tree_prices_its_next_sync_from_its_build() -> None:
    """qa E072: step 18 of streamlink, priced on step 17's ledger.

    Step 17 holds one build and 17 syncs; counted over all of them the tree
    read 4.5 brief calls a topic (lookups off, so one is the truth) and the
    range ran to $28.70. Step 18 placed 15 sections and cost $1.59.
    """
    before, after = _copy(STEPS / "step-17.db"), _copy(STEPS / "step-18.db")
    real = _cost(after, "streamlink") - _cost(before, "streamlink")

    made = estimate.sync(before, "streamlink", 15, 4)

    assert made.origin == estimate.LEDGER
    assert made.asks == pytest.approx(1.0, abs=0.05)
    low, high = made.subscription_range  # type: ignore[misc]
    assert low <= real <= high, (low, high, real)
