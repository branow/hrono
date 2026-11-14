"""The misfit-rate monitor: the health signal repair/settle read.

After a change batch, ``monitor`` measures the MISFIT RATE — how many chunks sit
in a cluster whose centroid is not their nearest. All vectors are unit length
and a centroid is the renormalized mean of its members' combined vectors, so
the decision is a plain dot product: for chunk c in cluster K, ``own = c.K`` and
``best_other = max over J != K of c.J``; c is a misfit iff ``best_other > own``.

A FORCE-ASSIGNED member is the exception that rule cannot see: it
was attached to its NEAREST centroid ignoring TAU, so ``own`` is the maximum by
construction and ``best_other > own`` is never true however alien it is. Such a
member is a misfit while its own similarity is below TAU — which is what
makes 0017's promise ("flagged so the misfit monitor re-checks it preferentially
and a mis-placed pioneer migrates once its real siblings form") readable.

Above the leaf the same question is asked in BRIEF space, over child edges
rather than sections: `levels.upper_misfits` counts a child attached by
proximity below TAU as a misfit of its parent, and its rows land in this same
table, so one rate and one set of repairs cover the whole tree.

Cost stays scale-independent: the per-cluster counts persist in ``misfit``, and
a batch re-checks only the DIRTY clusters it touched plus a bounded per-batch
sample (deterministic, and preferring clusters that hold a forced member) — the
global rate aggregates the stored rows without rescanning the corpus. The first
(post-build) run captures the baseline global rate; a fresh tree's rate is
nonzero by nature (HDBSCAN edge members lean toward neighbours), so repair
and settle compare RELATIVE to that baseline.
Monitor only MEASURES — acting on the rate is repair/settle.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

from hrono.cluster import store
from hrono.cluster.blend import combined_vector
from hrono.cluster.levels import upper_misfits
from hrono.cluster.placement import TAU
from hrono.embed.model import resolve_embedding_model
from hrono.jobs.model import Job
from hrono.jobs.ops import OPS, JobContext
from hrono.registry.collections.trees import DEFAULT_TREE

SAMPLE_SIZE = 32  # bounded per-batch re-check beyond the dirty clusters


def monitor(job: Job, context: JobContext) -> Mapping[str, object]:
    """Refresh misfit counts for the batch's dirty clusters (+ a sample)."""
    tree = job.tree or DEFAULT_TREE
    dirty = [int(node_id) for node_id in job.scope.get("dirty", [])]
    with context.database.write() as conn:
        model = str(resolve_embedding_model(conn, job.scope)["name"])
        centroids = store.node_centroids(conn, tree, model)
        all_nodes = sorted(centroids)
        first_run = baseline(conn, tree) is None
        if first_run:
            targets: Sequence[int] = all_nodes
        else:
            batch = _batch(conn, tree)
            targets = sorted(
                set(dirty)
                | set(
                    sample(
                        all_nodes,
                        dirty,
                        SAMPLE_SIZE,
                        batch,
                        store.forced_holders(conn, tree),
                    )
                )
            )
        write_misfits(
            conn, tree, _misfits(conn, tree, model, targets, centroids)
        )
        measure_upper_levels(conn, tree, model)
        if first_run:
            capture_baseline(conn, tree, global_rate(conn, tree))
        rate = global_rate(conn, tree)
        base = baseline(conn, tree)
    return {
        "measured": len(targets),
        "rate": round(rate, 4),
        "baseline": None if base is None else round(base, 4),
        # what an operator acts on is the MOVE, not the number
        "above_baseline": bool(base is not None and base > 0 and rate > base),
    }


def measure_upper_levels(
    conn: sqlite3.Connection, tree: str, model_name: str
) -> None:
    """Measure every level above the leaf, in topic-vector space.

    Upper levels are small — a handful of parents per level — so they are
    measured in full rather than sampled; the bounded sample exists for the
    thousands of sections at the bottom.
    """
    for level in _upper_levels(conn, tree):
        write_misfits(conn, tree, upper_misfits(conn, tree, level, model_name))


def _upper_levels(conn: sqlite3.Connection, tree: str) -> tuple[int, ...]:
    rows = conn.execute(
        "SELECT DISTINCT level FROM nodes WHERE tree = ? AND level > 0 "
        "ORDER BY level",
        (tree,),
    ).fetchall()
    return tuple(int(row["level"]) for row in rows)


def refresh(
    conn: sqlite3.Connection,
    tree: str,
    model_name: str,
    node_ids: Sequence[int],
) -> None:
    """Recompute and store misfit counts for exactly ``node_ids``."""
    centroids = store.node_centroids(conn, tree, model_name)
    write_misfits(
        conn, tree, _misfits(conn, tree, model_name, node_ids, centroids)
    )


@dataclass(frozen=True)
class Verdict:
    """One member's standing in the cluster that holds it.

    ``puller`` is the candidate cluster whose centroid is NEARER than the
    holder's — the comparison `_misfits` makes, kept rather than reduced to a
    count. The graph draws it and the health signal counts it,
    from this one comparison, so the picture and the number cannot disagree.
    """

    node_id: int
    section_id: int
    own: float
    puller: int | None
    misfit: bool


def verdicts(
    conn: sqlite3.Connection,
    model_name: str,
    node_ids: Sequence[int],
    centroids: Mapping[int, Sequence[float]],
) -> tuple[Verdict, ...]:
    """Judge every member of ``node_ids`` against the given candidates.

    The CANDIDATE SET is the caller's: the monitor judges against every cluster
    in the tree, the graph against the topics it has drawn. The rule is not the
    caller's.
    """
    judged: list[Verdict] = []
    # one matrix for the candidates, so a member costs one product, not one
    # Python loop per candidate (2,000 sections over 132 topics took a minute)
    names = list(centroids)
    matrix = np.array([centroids[name] for name in names], dtype=float)
    for node_id in node_ids:
        own_centroid = centroids.get(node_id)
        forced = store.forced_members(conn, node_id)
        for sid, content_hash, path in store.node_member_rows(conn, node_id):
            vector = combined_vector(conn, content_hash, path, model_name)
            if vector is None:
                continue
            own = _dot(vector, own_centroid) if own_centroid else -1.0
            nearest, best_other = _nearest_other(vector, names, matrix, node_id)
            # ONE comparison, read twice: the edge the graph draws and the
            # count the health signal stores cannot disagree about it.
            pulled = best_other > own
            judged.append(
                Verdict(
                    node_id=node_id,
                    section_id=sid,
                    own=own,
                    puller=nearest if pulled else None,
                    misfit=pulled or (sid in forced and own < TAU),
                )
            )
    return tuple(judged)


def _nearest_other(
    vector: Sequence[float],
    names: list[int],
    matrix: np.ndarray,
    node_id: int,
) -> tuple[int | None, float]:
    """The nearest candidate to ``vector`` but ``node_id``; first wins a tie."""
    if not len(names):
        return None, -1.0
    scores = matrix @ np.asarray(vector, dtype=float)
    if node_id in names:
        scores[names.index(node_id)] = -np.inf
    best = int(np.argmax(scores))
    if scores[best] <= -1.0:  # nothing else, or nothing nearer than "opposite"
        return None, -1.0
    return names[best], float(scores[best])


def _misfits(
    conn: sqlite3.Connection,
    tree: str,
    model_name: str,
    node_ids: Sequence[int],
    centroids: dict[int, tuple[float, ...]],
) -> tuple[tuple[int, int, int], ...]:
    judged = verdicts(conn, model_name, node_ids, centroids)
    return tuple(
        (
            node_id,
            sum(1 for v in judged if v.node_id == node_id and v.misfit),
            sum(1 for v in judged if v.node_id == node_id),
        )
        for node_id in node_ids
    )


def write_misfits(
    conn: sqlite3.Connection,
    tree: str,
    rows: Iterable[tuple[int, int, int]],
) -> None:
    now = _now()
    for node_id, misfits, members in rows:
        conn.execute(
            "INSERT INTO misfit(tree, node_id, misfits, members, updated_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(tree, node_id) DO UPDATE SET "
            "misfits = excluded.misfits, members = excluded.members, "
            "updated_at = excluded.updated_at",
            (tree, node_id, misfits, members, now),
        )


def global_rate(conn: sqlite3.Connection, tree: str) -> float:
    """The corpus misfit rate aggregated over the stored per-cluster counts."""
    row = conn.execute(
        "SELECT COALESCE(SUM(misfits), 0) AS m, COALESCE(SUM(members), 0) AS t "
        "FROM misfit WHERE tree = ?",
        (tree,),
    ).fetchone()
    return _rate(int(row["m"]), int(row["t"]))


def cluster_rate(conn: sqlite3.Connection, tree: str, node_id: int) -> float:
    """One cluster's misfit fraction of its members (0.0 if unmeasured)."""
    row = conn.execute(
        "SELECT misfits, members FROM misfit WHERE tree = ? AND node_id = ?",
        (tree, node_id),
    ).fetchone()
    if row is None:
        return 0.0
    return _rate(int(row["misfits"]), int(row["members"]))


def capture_baseline(conn: sqlite3.Connection, tree: str, rate: float) -> None:
    conn.execute(
        "INSERT INTO tree_batch(tree, batch, baseline) VALUES (?, 0, ?) "
        "ON CONFLICT(tree) DO UPDATE SET baseline = excluded.baseline",
        (tree, rate),
    )


def drop_baseline(conn: sqlite3.Connection, tree: str) -> None:
    """Forget the baseline, so the next monitor measures it afresh."""
    conn.execute(
        "UPDATE tree_batch SET baseline = NULL WHERE tree = ?", (tree,)
    )


def in_topic_space(conn: sqlite3.Connection, tree: str) -> bool:
    """Whether the tree's topics were last measured by brief AND folders.

    False only for a tree stored before that rule: its parents were chosen by
    the brief alone, so what it measures now is not what it was placed by.
    """
    row = conn.execute(
        "SELECT topic_space FROM tree_batch WHERE tree = ?", (tree,)
    ).fetchone()
    return row is None or bool(row["topic_space"])


def enter_topic_space(conn: sqlite3.Connection, tree: str) -> None:
    """Switch the tree to the topic rule, moving nothing.

    An edge stored as attached by proximity was placed by the old rule, so it
    is recorded unforced in place: an ordinary child of its parent, reviewed
    only when a sync rewrites it. Edges attached after this are reviewed.
    """
    conn.execute(
        "UPDATE node_children SET attached = 0 WHERE attached = 1 AND "
        "parent_id IN (SELECT id FROM nodes WHERE tree = ?)",
        (tree,),
    )
    conn.execute(
        "UPDATE tree_batch SET topic_space = 1 WHERE tree = ?", (tree,)
    )


def baseline(conn: sqlite3.Connection, tree: str) -> float | None:
    row = conn.execute(
        "SELECT baseline FROM tree_batch WHERE tree = ?", (tree,)
    ).fetchone()
    return (
        None
        if row is None or row["baseline"] is None
        else float(row["baseline"])
    )


def sample(
    node_ids: Sequence[int],
    exclude: Sequence[int],
    k: int,
    seed: int,
    prefer: Iterable[int] = (),
) -> tuple[int, ...]:
    """A deterministic, bounded pick of non-dirty clusters (batch-stamped).

    ``prefer`` jumps the round-robin: clusters holding a force-assigned member
    are the ones 0017 promised to re-check preferentially, and a pioneer only
    leaves once someone looks at it again.

    The preferred slice ROTATES with the batch, exactly as the remainder does.
    Sorted id order would starve every holder past the thirty-second for ever
    once a corpus held more forced holders than ``SAMPLE_SIZE``, because the
    same lowest ids would be re-checked on every batch regardless of the clock.
    """
    candidates = sorted(set(node_ids) - set(exclude))
    if not candidates or k <= 0:
        return ()
    if k >= len(candidates):
        return tuple(candidates)
    preferred = [n for n in candidates if n in set(prefer)]
    first = _rotate(preferred, k, seed)
    rest = [n for n in candidates if n not in set(prefer)]
    room = k - len(first)
    if room <= 0 or not rest:
        return tuple(first)
    if room >= len(rest):
        return tuple(first + rest)
    return tuple(first + _rotate(rest, room, seed))


def _rotate(pool: Sequence[int], k: int, seed: int) -> list[int]:
    """Up to ``k`` from ``pool``, starting where the batch clock points."""
    if len(pool) <= k:
        return list(pool)
    start = seed % len(pool)
    return [pool[(start + i) % len(pool)] for i in range(k)]


def _batch(conn: sqlite3.Connection, tree: str) -> int:
    row = conn.execute(
        "SELECT batch FROM tree_batch WHERE tree = ?", (tree,)
    ).fetchone()
    return int(row["batch"]) if row is not None else 0


def _rate(misfits: int, total: int) -> float:
    return misfits / total if total else 0.0


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _now() -> str:
    return datetime.now(UTC).isoformat()


OPS["monitor"] = monitor
