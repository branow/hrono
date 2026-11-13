"""The ``cluster-briefs`` op: build the next tree level up from a level's brief.

The tree is recursive — cluster -> brief -> embed briefs -> cluster the briefs
-> ... to root — so this reuses the SAME embed and cluster build
over BRIEF TEXT instead of leaf sections, proving the pipeline is level-agnostic
not section-only. For a source level N: register each level-N node's brief text
as embeddable content (embed-once by content hash), run the embed op to
vectorise it, then cluster the topic vectors with the cluster build (same baked
constants) and persist level N+1 nodes whose members are the level-N node ids
(via node_children).

A topic is placed by its brief AND where its files live, as a section is: its
clustering vector is ``[sqrt(0.6) brief ; sqrt(0.4) folders]`` (``blend``), the
folders being the renormalised mean of the ``folder_vector`` of every section
under it, not their common root. A re-brief alone then cannot move a topic: the
half of its place that the words do not decide stays where the files are.
Heavy compute runs outside the write lock, as in the cluster build.
"""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Callable, Collection, Sequence

from hrono import pins
from hrono.cluster import ClusterError, store
from hrono.cluster.blend import FOLDER_DIMS, clustering_vector, folder_features
from hrono.cluster.placement import TAU
from hrono.embed.model import resolve_embedding_model
from hrono.embed.op import embed
from hrono.embed.store import get_vector
from hrono.ingest.identity import content_hash
from hrono.ingest.store import upsert_content
from hrono.jobs.model import Job
from hrono.jobs.ops import OPS, JobContext
from hrono.registry.collections.trees import DEFAULT_TREE
from hrono.summarize import briefs

Builder = Callable[..., object]


def cluster_briefs(
    job: Job,
    context: JobContext,
    *,
    build: Builder | None = None,
    encoder_for: object | None = None,
) -> None:
    """Cluster a level's briefs into the next level up (members = node ids)."""
    builder = build if build is not None else _load_builder()
    tree = job.tree or DEFAULT_TREE
    source_level = _source_level(job.scope)

    with context.database.connect() as conn:
        node_briefs = briefs.level_briefs(conn, tree, source_level)
    if not node_briefs:
        return

    with context.database.write() as conn:
        for _, text in node_briefs:
            body = text.encode("utf-8")
            upsert_content(conn, content_hash(body), body)

    embed(job, context, encoder_for=encoder_for)

    with context.database.connect() as conn:
        model_name = str(resolve_embedding_model(conn, job.scope)["name"])
        placed = level_vectors(conn, tree, source_level, model_name)
    ready = [
        (node_id, placed[node_id])
        for node_id, _ in node_briefs
        if node_id in placed
    ]
    if not ready:
        return

    child_ids = [node_id for node_id, _ in ready]
    vectors = [vec for _, vec in ready]
    result = builder(vectors, init=None)

    members = [
        (label, child_ids[i], result.attached[i], sim)
        for i, (label, sim) in enumerate(
            zip(result.labels, result.assignment_similarity, strict=True)
        )
    ]
    with context.database.write() as conn:
        store.replace_level(conn, tree, source_level + 1, members)


def attach_orphans(
    job: Job,
    context: JobContext,
    *,
    level: int = 0,
    encoder_for: object | None = None,
) -> tuple[tuple[int, int, float], ...]:
    """Parent every unparented node at ``level`` under its nearest node above.

    ATTACH-ONLY: a leaf the incubator emits after ``build_tree`` has
    recursed to a root is briefed but has no parent, and ``root.md``'s children
    are rendered from parent edges — so the topic is written to the export and
    unreachable in it.

    ``level`` generalises that rule upward, because a node at ANY level can
    lose its parent, not only a leaf. ``cluster_briefs`` groups only the nodes
    that HAVE briefs, so an upper node whose brief failed or was rejected
    is simply absent from its parent's grouping — and a collector that stopped
    at level 0 would never bring it back. An orphan up there
    takes its whole subtree out of the export with it.

    Re-clustering the level above for one new leaf would churn every sibling's
    membership and invalidate the briefs over them, which is the incremental
    promise inverted; this places the leaf by the same move the placement rule
    makes at level 0, in the same space the level above was clustered in: the
    topic vector (its BRIEF and its sections' folders) against each candidate
    parent's centroid (the mean of its children's topic vectors), best dot
    product wins.

    Below TAU it still attaches, to the nearest parent, recorded as
    ``attached = 1`` — the schema's meaning of the flag (0009_nodes.sql): 1 is
    "attached by proximity", 0 is a confident, density-core placement. Parking
    is not available one level up: a node under no parent is unreachable, which
    is worse than an imperfect parent, so this mirrors the incubator's
    force-assign rather than its park.

    The flag now has a reader: ``upper_misfits`` counts a below-TAU
    attached child as a misfit of its parent, and ``migrate_children`` moves it
    once a better-fitting parent exists. Without that reader a poor attachment
    would last FOREVER: no full rebuild re-derives the level, because nothing
    deletes an upper brief, so ``_highest_brief_level`` never drops back and
    ``build_tree`` starts at the root and stops.

    The similarity is recorded on EVERY row, confident or not: it costs nothing
    (no reader to break), and a placement's score is exactly what a future
    misfit check one level up needs. That differs from ``node_members``, whose
    convention leaves it null for core members; 0012_node_children.sql records
    the divergence.

    Returns (child, parent, similarity) per attachment; empty when there is
    nothing to attach or no level above yet (a corpus whose tree is a single
    level is normal — ``_collect_root`` gives it a root first).
    """
    tree = job.tree or DEFAULT_TREE
    with context.database.connect() as conn:
        leaf_briefs = briefs.level_briefs(conn, tree, level)
        homeless = set(store.unparented(conn, tree, level))
        orphans = [(nid, text) for nid, text in leaf_briefs if nid in homeless]
        parent_level = _parent_level(conn, tree, level)
    if not orphans or parent_level is None:
        return ()

    # every leaf brief, not just the orphans': a candidate parent's centroid is
    # the mean of its CHILDREN's brief vectors, and a sibling re-briefed since
    # the level above was clustered has no vector for its current text yet.
    with context.database.write() as conn:
        for _, text in leaf_briefs:
            body = text.encode("utf-8")
            upsert_content(conn, content_hash(body), body)
    embed(job, context, encoder_for=encoder_for)

    with context.database.connect() as conn:
        model_name = str(resolve_embedding_model(conn, job.scope)["name"])
        centroids = _parent_centroids(conn, tree, parent_level, model_name)
        vectors = level_vectors(conn, tree, level, model_name)
    if not centroids:
        return _collect_under_single_parent(
            context, tree, parent_level, orphans
        )

    attached: list[tuple[int, int, float]] = []
    with context.database.write() as conn:
        for node_id, _ in orphans:
            vector = vectors.get(node_id)
            if vector is None:
                continue
            parent, similarity = _nearest(vector, centroids)
            store.add_child(
                conn,
                parent,
                node_id,
                attached=similarity < TAU,  # 1 = by proximity, not confident
                similarity=similarity,
            )
            attached.append((node_id, parent, similarity))
    return tuple(attached)


def upper_misfits(
    conn: sqlite3.Connection, tree: str, level: int, model_name: str
) -> tuple[tuple[int, int, int], ...]:
    """Misfit counts for the parents at ``level``, measured over their children.

    The level >= 1 twin of ``monitor._misfits``, over topic vectors rather than
    section vectors: a child is a misfit of its parent when some other
    parent's centroid is nearer, OR when it was attached by proximity and sits
    below TAU. The second half is the one that matters — attach places a child
    under the NEAREST parent, so ``best_other > own`` can never fire for the
    placements this exists to review, exactly as a force-assigned member is
    invisible to the level-0 rule.

    Rows are ``(parent_id, misfits, children)``, the shape ``misfit`` stores, so
    upper levels land in the same table the rate and the repairs already read.
    """
    kids = _children_vectors(conn, tree, level, model_name)
    centroids = _centroids(kids)
    rows: list[tuple[int, int, int]] = []
    for parent_id in sorted(centroids):
        attached = store.attached_children(conn, parent_id)
        misfits = children = 0
        for child_id, vector in kids[parent_id]:
            children += 1
            own = _dot(vector, centroids[parent_id])
            best_other = max(
                (
                    _dot(vector, centroid)
                    for other, centroid in centroids.items()
                    if other != parent_id
                ),
                default=-1.0,
            )
            if best_other > own or (child_id in attached and own < TAU):
                misfits += 1
        rows.append((parent_id, misfits, children))
    return tuple(rows)


def migrate_children(
    conn: sqlite3.Connection,
    tree: str,
    level: int,
    model_name: str,
    only: Collection[int] | None = None,
) -> int:
    """Move this level's misfit children to the parent that fits them better.

    A child whose PARENTING is pinned is never moved. With ``only``, no child
    outside it moves: a sync passes the topics it rewrote, so a topic nothing
    touched stays where it is however the rule that placed it has changed.

    ``repair.migrate`` one level up, and the same rule: a child moves only when
    another parent actually scores higher, so a child with nowhere better keeps
    its place AND its flag, and the next pass looks again. Moving it records the
    placement unforced, so the flag keeps meaning "not yet revisited".
    """
    kids = _children_vectors(conn, tree, level, model_name)
    centroids = _centroids(kids)
    held = pins.pinned(conn, pins.PARENTING)
    moves: list[tuple[int, int, float]] = []
    for parent_id in sorted(centroids):
        others = {p: c for p, c in centroids.items() if p != parent_id}
        if not others:
            continue
        for child_id, vector in kids[parent_id]:
            if child_id in held or (only is not None and child_id not in only):
                continue  # a human hung it here, or nothing touched it
            target, best = _nearest(vector, others)
            if best > _dot(vector, centroids[parent_id]):
                moves.append((child_id, target, best))
    for child_id, target, similarity in moves:
        store.move_child(conn, child_id, target, similarity=similarity)
    return len(moves)


def replace_children(
    conn: sqlite3.Connection, tree: str, node_id: int, model_name: str
) -> tuple[tuple[int, int, float], ...]:
    """Re-place a retiring node's children under the best REMAINING parent.

    The upper-level twin of ``repair.retire``: that re-places a leaf topic's
    MEMBERS through the placement rule, and this re-places an upper topic's
    CHILDREN through attach-by-proximity — the child's topic vector against
    each candidate parent's centroid, nearest wins, attaching below TAU rather
    than parking because a node with no parent is unreachable and that is worse
    than an imperfect parent.

    A child moves to a SIBLING of the node being retired, never to its
    grandparent: a parent sits exactly one level up (0012_node_children.sql),
    and a child promoted two levels would break the invariant a manual move
    refuses.

    Returns (child, new parent, similarity) per move. Empty when the node has
    no children, or when nothing is left at its level to receive them — the
    caller decides whether that is a refusal.
    """
    level = _level_of(conn, node_id)
    if level is None:
        return ()
    kids = _children_vectors(conn, tree, level, model_name)
    centroids = _centroids(kids)
    others = {nid: c for nid, c in centroids.items() if nid != node_id}
    if not others:
        return ()
    moved: list[tuple[int, int, float]] = []
    for child_id, vector in kids.get(node_id, ()):
        target, similarity = _nearest(vector, others)
        store.move_child(conn, child_id, target, similarity=similarity)
        moved.append((child_id, target, similarity))
    return tuple(moved)


def has_siblings(conn: sqlite3.Connection, tree: str, node_id: int) -> bool:
    """Whether any OTHER node shares this node's level in this tree."""
    level = _level_of(conn, node_id)
    if level is None:
        return False
    row = conn.execute(
        "SELECT 1 FROM nodes WHERE tree = ? AND level = ? AND id != ? LIMIT 1",
        (tree, level, node_id),
    ).fetchone()
    return row is not None


def _level_of(conn: sqlite3.Connection, node_id: int) -> int | None:
    row = conn.execute(
        "SELECT level FROM nodes WHERE id = ?", (node_id,)
    ).fetchone()
    return None if row is None else int(row["level"])


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _collect_under_single_parent(
    context: JobContext,
    tree: str,
    parent_level: int,
    orphans: Sequence[tuple[int, str]],
) -> tuple[tuple[int, int, float], ...]:
    """Re-collect leaves under a top node that has lost all its children.

    A rebuild that re-mints leaf ids cascades the root's edges away with the
    nodes they pointed at, and ``build_tree`` does not notice: it starts at the
    highest BRIEFED level, finds the root there, and ``_collect_root`` sees one
    top node and calls the tree built. The result is a childless root and a
    level of unreachable leaves. With no children there is no centroid to place
    by, so this collects rather than places — the same move ``_collect_root``
    makes, recorded the same way (``attached`` 0, no similarity).
    """
    with context.database.connect() as conn:
        parents = [
            int(row["id"])
            for row in conn.execute(
                "SELECT id FROM nodes WHERE tree = ? AND level = ?",
                (tree, parent_level),
            ).fetchall()
        ]
    if len(parents) != 1:
        parents = _sole_ancestor(context, tree, parent_level)
    if len(parents) != 1:
        return ()
    with context.database.write() as conn:
        for node_id, _ in orphans:
            store.add_child(
                conn, parents[0], node_id, attached=False, similarity=None
            )
    return tuple((node_id, parents[0], 0.0) for node_id, _ in orphans)


def _sole_ancestor(
    context: JobContext, tree: str, from_level: int
) -> list[int]:
    """The nearest level ABOVE ``from_level`` holding exactly one node.

    When SEVERAL candidate parents are childless there is no centroid to place
    by and no single node to collect under, so the search moves up: a level
    whose every node lost its children carries no information, and the node
    above it does. Collecting there keeps every leaf reachable instead of
    leaving the whole corpus linked from nothing.
    """
    with context.database.connect() as conn:
        rows = conn.execute(
            "SELECT level, COUNT(*) AS n FROM nodes WHERE tree = ? "
            "AND level > ? GROUP BY level ORDER BY level",
            (tree, from_level),
        ).fetchall()
        for row in rows:
            if int(row["n"]) != 1:
                continue
            sole = conn.execute(
                "SELECT id FROM nodes WHERE tree = ? AND level = ?",
                (tree, int(row["level"])),
            ).fetchone()
            return [int(sole["id"])]
    return []


def _parent_level(
    conn: sqlite3.Connection, tree: str, level: int = 0
) -> int | None:
    """The lowest level above ``level`` that any node lives at, if any."""
    row = conn.execute(
        "SELECT MIN(level) AS level FROM nodes WHERE tree = ? AND level > ?",
        (tree, level),
    ).fetchone()
    return None if row is None or row["level"] is None else int(row["level"])


def _parent_centroids(
    conn: sqlite3.Connection, tree: str, level: int, model_name: str
) -> dict[int, tuple[float, ...]]:
    """Each parent's centroid: the mean of its children's topic vectors."""
    return _centroids(_children_vectors(conn, tree, level, model_name))


def _centroids(
    kids: dict[int, tuple[tuple[int, tuple[float, ...]], ...]],
) -> dict[int, tuple[float, ...]]:
    return {
        parent_id: _mean([vector for _, vector in children])
        for parent_id, children in kids.items()
        if children
    }


def _children_vectors(
    conn: sqlite3.Connection, tree: str, level: int, model_name: str
) -> dict[int, tuple[tuple[int, tuple[float, ...]], ...]]:
    """(child id, topic vector) of the children of every parent at ``level``.

    Children without a brief vector are left out; a parent with none is absent.
    """
    placed = level_vectors(conn, tree, level - 1, model_name)
    out: dict[int, list[tuple[int, tuple[float, ...]]]] = {}
    for row in conn.execute(
        "SELECT c.parent_id AS parent, c.child_id AS child "
        "FROM node_children c JOIN nodes p ON p.id = c.parent_id "
        "WHERE p.tree = ? AND p.level = ? ORDER BY c.parent_id, c.child_id",
        (tree, level),
    ):
        if int(row["child"]) in placed:
            out.setdefault(int(row["parent"]), []).append(
                (int(row["child"]), placed[int(row["child"])])
            )
    return {parent: tuple(children) for parent, children in out.items()}


def level_vectors(
    conn: sqlite3.Connection, tree: str, level: int, model_name: str
) -> dict[int, tuple[float, ...]]:
    """The clustering vector of every briefed topic at ``level``.

    ``[sqrt(0.6) brief ; sqrt(0.4) folders]`` (see the module doc); a topic
    whose brief has no vector yet is absent.
    """
    folders = _topic_folders(conn, tree, level)
    out: dict[int, tuple[float, ...]] = {}
    for row in conn.execute(
        "SELECT n.id AS id, b.text AS text FROM nodes n "
        "JOIN briefs b ON b.node_id = n.id WHERE n.tree = ? AND n.level = ? "
        "ORDER BY n.id",
        (tree, level),
    ):
        vector = get_vector(
            conn, content_hash(row["text"].encode("utf-8")), model_name
        )
        if vector is not None:
            out[int(row["id"])] = clustering_vector(
                vector, folders.get(int(row["id"]), (0.0,) * FOLDER_DIMS)
            )
    return out


def _topic_folders(
    conn: sqlite3.Connection, tree: str, level: int
) -> dict[int, tuple[float, ...]]:
    """Each topic at ``level``: the renormalised mean of the folder vectors of
    every section under it, in one walk down the level's subtrees."""
    sums: dict[int, dict[int, float]] = {}
    for row in conn.execute(
        "WITH RECURSIVE under(root, node) AS ("
        "SELECT id, id FROM nodes WHERE tree = ? AND level = ? "
        "UNION ALL SELECT u.root, c.child_id FROM under u "
        "JOIN node_children c ON c.parent_id = u.node) "
        "SELECT u.root AS root, s.source AS source, s.path AS path "
        "FROM under u JOIN node_members m ON m.node_id = u.node "
        "JOIN sections s ON s.id = m.section_id",
        (tree, level),
    ):
        total = sums.setdefault(int(row["root"]), {})
        for bucket, value in folder_features(row["source"], row["path"]):
            total[bucket] = total.get(bucket, 0.0) + value
    out: dict[int, tuple[float, ...]] = {}
    for root, total in sums.items():
        dense = [0.0] * FOLDER_DIMS
        for bucket, value in total.items():
            dense[bucket] = value
        out[root] = _unit(dense)
    return out


def _mean(vectors: Sequence[Sequence[float]]) -> tuple[float, ...]:
    total = [
        sum(values) / len(vectors) for values in zip(*vectors, strict=True)
    ]
    return _unit(total)


def _nearest(
    vector: Sequence[float], centroids: dict[int, tuple[float, ...]]
) -> tuple[int, float]:
    scored = [
        (sum(a * b for a, b in zip(vector, centroid, strict=True)), parent_id)
        for parent_id, centroid in centroids.items()
    ]
    similarity, parent_id = max(scored)
    return parent_id, similarity


def _source_level(scope: dict[str, object]) -> int:
    level = scope.get("level")
    return int(level) if isinstance(level, int) else 0


def _unit(vec: Sequence[float]) -> tuple[float, ...]:
    norm = math.sqrt(sum(value * value for value in vec))
    if norm == 0.0:
        return tuple(vec)
    return tuple(value / norm for value in vec)


def _load_builder() -> Builder:
    try:
        from hrono.cluster.build import build_clusters
    except ImportError as exc:
        raise ClusterError("clustering backend is not installed") from exc
    return build_clusters


OPS["cluster-briefs"] = cluster_briefs
