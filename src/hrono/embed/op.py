"""The ``embed`` job op: vectorise stored content, content-addressed and once.

Resolves the target embedding model (named by the job scope, or the sole
embedding-kind model in the registry), selects the content hashes that have no
vector for it yet (``contents``), embeds only those in batches through the
encoder that model asks for — in process, or over HTTP when it names a
connection — and stores each vector keyed by (hash, model). A re-run
finds nothing missing (idempotent); a different model embeds under its own
key. A local model reads only local content and needs no cipher; a remote one
needs it to read its connection's key. Registers into the op
registry so the worker dispatches ``embed``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

from hrono.cluster.blend import condense_model, path_body
from hrono.embed import store
from hrono.embed.encoders import encoder_for_model
from hrono.embed.model import resolve_embedding_model
from hrono.embed.runner import EmbedError, Encoder, batch_size, embed_texts
from hrono.embed.runner import encoder_for as _default_encoder_for
from hrono.ingest.identity import content_hash
from hrono.ingest.store import get_content, upsert_content
from hrono.jobs.model import Job
from hrono.jobs.ops import OPS, JobContext
from hrono.registry.collections.trees import DEFAULT_TREE, sources_of


def embed(
    job: Job,
    context: JobContext,
    *,
    encoder_for: object | None = None,
) -> Mapping[str, int]:
    """Embed every stored content hash missing a vector; report how many."""
    factory = encoder_for if encoder_for is not None else _default_encoder_for
    with context.database.connect() as conn:
        config = resolve_embedding_model(conn, job.scope)
    model_name = str(config["name"])
    tree = job.tree or DEFAULT_TREE
    with context.database.write() as conn:
        _register_condensations(conn, tree)
    with context.database.connect() as conn:
        allowed = _allowed(conn, tree)
        foreign = _foreign_condensations(conn) if allowed is None else ()
        hashes = tuple(
            digest
            for digest in store.missing(conn, model_name)
            if (allowed is None or digest in allowed) and digest not in foreign
        )
        bodies = [get_content(conn, digest) for digest in hashes]
    if not hashes:
        return {"embedded": 0}

    texts = [(body or b"").decode("utf-8", "replace") for body in bodies]
    encode: Encoder = encoder_for_model(context, config, factory)
    vectors = embed_texts(texts, batch_size(_params(config)), encode)

    dims = _declared_dims(config)
    with context.database.write() as conn:
        for digest, vector in zip(hashes, vectors, strict=True):
            if dims is not None and len(vector) != dims:
                raise EmbedError(
                    f"embedding dims mismatch: declared {dims}, "
                    f"got {len(vector)}"
                )
            store.upsert_vector(conn, digest, model_name, vector)
    return {"embedded": len(hashes)}


def _register_condensations(conn: object, tree: str) -> None:
    """Store each condensation's text as a body, so it can be embedded.

    A condensation stored before clustering read them by vector has no body;
    without one the tree's old sections would stay on their raw vectors
    while new ones are placed on the condensation's.
    """
    scope = sources_of(conn, tree)  # type: ignore[arg-type]
    for text in _condensations(conn, scope):
        body = text.encode("utf-8")
        upsert_content(conn, content_hash(body), body)


def _condensations(
    conn: object, scope: tuple[str, ...] | None
) -> tuple[str, ...]:
    """The current condense model's condensations of the scope's sections.

    Only that model's: placement reads no other, so embedding another's would
    be paid for and never used. An unscoped tree (None) is every section.
    """
    model = condense_model(conn)  # type: ignore[arg-type]
    if model is None:
        return ()
    where, args = "", ()
    if scope is not None:
        where = " AND s.source IN (SELECT value FROM json_each(?))"
        args = (json.dumps(list(scope)),)
    return tuple(
        str(row["text"])
        for row in conn.execute(  # type: ignore[attr-defined]
            "SELECT DISTINCT d.text AS text FROM condensations d "
            "JOIN sections s ON s.content_hash = d.content_hash "
            f"WHERE d.model_name = ?{where}",  # noqa: S608
            (model, *args),
        ).fetchall()
    )


def _foreign_condensations(conn: object) -> frozenset[str]:
    """Hashes of other condense models' condensation texts.

    The unscoped path embeds every stored body; a body left by a former
    condense model is never read by placement, so it must not be paid for.
    A text the current model also produced stays.
    """
    model = condense_model(conn)  # type: ignore[arg-type]
    rows = conn.execute(  # type: ignore[attr-defined]
        "SELECT text, model_name = ? AS own FROM condensations",
        (model,),
    ).fetchall()
    own = {content_hash(str(r["text"]).encode()) for r in rows if r["own"]}
    return frozenset(
        h
        for r in rows
        if not r["own"]
        and (h := content_hash(str(r["text"]).encode())) not in own
    )


def _allowed(conn: object, tree: str) -> frozenset[str] | None:
    """The content hashes ``tree`` may pay to embed, or None for all of them.

    Embed runs as a stage of ONE tree's build or sync, and an unscoped
    ``missing`` made that run vectorise every other tree's pending bodies too
    (and every orphan content row nothing references). The set is everything
    the tree's pipeline reads vectors for:

    - its sources' section and passage bodies;
    - its own nodes' brief sections and passages (their source is the
      synthetic ``node-<id>``);
    - the PATH strings of all of the above, which the blend embeds as
      content keyed by the hash of the path's bytes — computable only here,
      so they are hashed in Python over the distinct paths;
    - each brief's whole text, which ``cluster_briefs`` registers as one body;
    - the condensations of its sections, which clustering reads them by.
    """
    scope = sources_of(conn, tree)  # type: ignore[arg-type]
    if scope is None:
        return None
    named = json.dumps(list(scope))
    hashes: set[str] = set()
    paths: set[str] = set()
    for table in ("sections", "passages"):
        for row in conn.execute(  # type: ignore[attr-defined]
            f"SELECT DISTINCT content_hash, path FROM {table} "  # noqa: S608
            "WHERE source IN (SELECT value FROM json_each(?)) "
            "OR (source_type = 'node' AND source IN "
            "(SELECT 'node-' || id FROM nodes WHERE tree = ?))",
            (named, tree),
        ).fetchall():
            hashes.add(str(row["content_hash"]))
            paths.add(str(row["path"]))
    for row in conn.execute(  # type: ignore[attr-defined]
        "SELECT b.text AS text FROM briefs b "
        "JOIN nodes n ON n.id = b.node_id WHERE n.tree = ?",
        (tree,),
    ).fetchall():
        hashes.add(content_hash(str(row["text"]).encode("utf-8")))
    for text in _condensations(conn, scope):
        hashes.add(content_hash(text.encode("utf-8")))
    hashes.update(content_hash(path_body(path)) for path in paths)
    return frozenset(hashes)


def _params(config: dict[str, object]) -> dict[str, object]:
    params = config.get("params")
    return params if isinstance(params, dict) else {}


def _declared_dims(config: dict[str, object]) -> int | None:
    dims = _params(config).get("dims")
    return int(dims) if dims is not None else None


OPS["embed"] = embed
