"""The ``propagate`` op: climb a changed topic up the tree.

The last piece of the incremental promise. After ``update`` re-places changed
chunks and dirties LEAF briefs, the upper levels are stale-blind: an upper
node's signature is its child NODE IDS, and a sticky-placed leaf keeps its id,
so a parent whose child's BRIEF changed looks fresh. ``propagate`` closes that —
for each leaf whose membership changed it judges the new content against the
stored brief (best-of-3, judge role, OUTSIDE the database lock, on the brief
stage's pool), and on a material verdict marks ancestor briefs stale: a minor
one the parent only, a major one the path (bounded by D_MAX),
bumping a per-tree drift counter that feeds the settle trigger.

IDEMPOTENT PER MEMBER SET: a judged leaf records the signature it was
judged against, so a reclaimed re-run of the same job re-issues no completions,
writes no second audit row and bumps no drift — while a leaf whose membership
genuinely changes afterwards is selected again. The drift bump needs no second
guard of its own: ``_bump_drift`` is reachable only through that selection.

MARKS ONLY: it never regenerates a brief. A later ``brief``/``brief-upper`` pass
regenerates exactly the marked-stale ancestors (selectively, via brief
freshness). Every judged topic and every propagate/skip decision is written to
``update_log`` — the audit trail the dashboard reads. Constants are baked
(D_MAX 5, best-of-3).
"""

from __future__ import annotations

import difflib
import json
import re
import sqlite3
import string
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from hrono.db.update_log import record
from hrono.jobs.model import Job
from hrono.jobs.ops import OPS, JobContext
from hrono.llm.client import Completion, CompletionRequest
from hrono.llm.providers import client_for
from hrono.recall.brief_passages import store_brief
from hrono.registry.collections.trees import DEFAULT_TREE
from hrono.summarize import briefs, lookup, mechanical, pool, spend
from hrono.summarize.resolve import (
    producer_model_name,
    resolve_prompt,
    resolve_text_model,
)

_LEAF_LEVEL = 0
D_MAX = 5  # cap the climb at five levels above the changed leaf
BEST_OF = 3  # judge panel size; majority verdict
_RANK = {"none": 0, "mechanical": 1, "minor": 2, "major": 3}
_DRIFT = {"minor": 1, "major": 2}
_REACH = {"minor": 1, "major": D_MAX}  # a minor change stops at the parent
_VERDICTS = frozenset(_RANK)
_NOTHING = frozenset({"none", "mechanical"})  # verdicts that mark nothing
AST_EQUAL = "ast-equal"  # the gate that decided without a model
JUDGE = "judge"
_RETRIES = 1  # one re-ask per panel member before it abstains
_SPAN = 6000  # characters of one side of a looked-up file's change
_AROUND = 10  # lines of the file shown on each side of a changed place
_JUDGE_MAX_TOKENS = 16  # a verdict is one word; prose replies stay cheap


@dataclass(frozen=True)
class _Topic:
    node_id: int
    source: str  # the change: condensations added or changed, and removed
    summary: str  # its stored brief text
    signature: str  # the member set being judged (the re-run marker)
    used: bool = False  # judged for a looked-up file, not its own members
    mechanical: bool = False  # every change in it passed the gate: no call


def propagate(
    job: Job,
    context: JobContext,
    *,
    client: Completion | None = None,
) -> Mapping[str, object]:
    """Judge each changed leaf and mark its ancestors stale on drift."""
    tree = job.tree or DEFAULT_TREE
    with context.database.connect() as conn:
        model = resolve_text_model(conn, job.scope, "judge")
        _prompt_name, template = resolve_prompt(conn, "judge")
        # the judge reads what CONDENSE produced, not what the judge model is
        # called — the same producer rule `brief` follows.
        condense_model = producer_model_name(conn, job.scope, "condense")
        topics = _changed_leaves(conn, tree, condense_model)
        topics += _changed_uses(
            conn, tree, condense_model, {t.node_id for t in topics}
        )
    if not topics:
        return _outcome(())

    spent: list[tuple[int, int]] = []
    verdicts: list[tuple[_Topic, str | None]] = []
    gated = [topic for topic in topics if topic.mechanical]
    for topic in gated:
        verdicts.append((topic, "mechanical"))
    if gated:
        with context.database.write() as conn:
            for topic in gated:
                _record(conn, tree, topic, "mechanical", AST_EQUAL)
    asked = [topic for topic in topics if not topic.mechanical]
    if not asked:
        return _outcome(tuple(verdict for _topic, verdict in verdicts))
    completion = client_for(context, model, "judge", client=client)

    def judge(topic: _Topic) -> tuple[str | None, list[tuple[int, int]]]:
        cost: list[tuple[int, int]] = []
        return _judge(completion, model, template, topic, cost), cost

    def keep(topic: _Topic, judged: tuple[str | None, list]) -> None:
        verdict, cost = judged
        spent.extend(cost)
        verdicts.append((topic, verdict))
        with context.database.write() as conn:
            _record(conn, tree, topic, verdict, JUDGE)

    pool.mapped(
        asked,
        judge,
        keep,
        workers=pool.width(),
        proceed=pool.running(context, job),
        named=lambda topic: f"topic {topic.node_id}",
    )
    return _outcome(tuple(verdict for _topic, verdict in verdicts), spent)


def _outcome(
    verdicts: Sequence[str | None],
    spent: Sequence[tuple[int, int]] = (),
) -> Mapping[str, object]:
    """What this run did, for the operator rather than the audit table.

    ``abstained`` is the count that matters: those topics CHANGED and were not
    judged, so their ancestors were correctly left unmarked and a stale brief
    is still being served. ``incomplete`` is the one field a reader has to
    check to know the job did less than it was asked.
    """
    abstained = sum(1 for verdict in verdicts if verdict is None)
    return {
        "judged": len(verdicts) - abstained,
        "propagated": sum(1 for v in verdicts if v not in _NOTHING | {None}),
        "skipped": sum(1 for v in verdicts if v == "none"),
        "mechanical": sum(1 for v in verdicts if v == "mechanical"),
        "abstained": abstained,
        "incomplete": abstained > 0,
        **({"tokens": tokens} if (tokens := spend.counts(spent)) else {}),
    }


def _changed_leaves(
    conn: sqlite3.Connection, tree: str, model_name: str
) -> tuple[_Topic, ...]:
    """Leaf nodes whose membership changed (a stored brief, signature drift)."""
    topics: list[_Topic] = []
    for row in conn.execute(
        "SELECT id FROM nodes WHERE tree = ? AND level = ? ORDER BY id",
        (tree, _LEAF_LEVEL),
    ).fetchall():
        node_id = int(row["id"])
        brief = briefs.get(conn, node_id)
        if brief is None:
            continue
        signature = briefs.member_signature(conn, node_id)
        if signature == brief["member_signature"]:
            continue
        if signature == brief["judged_signature"]:
            continue  # already judged at this exact member set
        source, only_mechanical = _change(conn, node_id, model_name, brief)
        topics.append(
            _Topic(
                node_id,
                source,
                brief["text"],
                signature,
                mechanical=only_mechanical,
            )
        )
    return tuple(topics)


def _changed_uses(
    conn: sqlite3.Connection,
    tree: str,
    model_name: str,
    judged: set[int],
) -> tuple[_Topic, ...]:
    """Leaves whose brief took a statement from a file that has changed.

    Such a file is in another topic, so the leaf's own member signature never
    moves for it: these rows are the only thing that says the brief may now
    be wrong. A leaf already judged for its own members is left to that.
    """
    topics: list[_Topic] = []
    for row in conn.execute(
        "SELECT DISTINCT u.node_id AS node_id FROM brief_uses u "
        "JOIN nodes n ON n.id = u.node_id WHERE n.tree = ? ORDER BY 1",
        (tree,),
    ).fetchall():
        node_id = int(row["node_id"])
        moved = lookup.changed_uses(conn, node_id)
        brief = briefs.get(conn, node_id)
        if node_id in judged or not moved or brief is None:
            continue
        parts = [
            _used_change(conn, file, statement, before, brief["text"])
            for file, statement, before in moved
        ]
        parts = [part for part in parts if part is not None]
        topics.append(
            _Topic(
                node_id,
                "LOOKED-UP FILES THAT CHANGED:\n\n" + "\n\n".join(parts),
                brief["text"],
                brief["member_signature"],
                used=True,
                mechanical=not parts,
            )
        )
    return tuple(topics)


def _used_change(
    conn: sqlite3.Connection,
    file: str,
    statement: str,
    before: tuple[str, ...],
    brief: str,
) -> str | None:
    """A looked-up file's change: what it said, what it says, and the diff.

    ``None`` when the change is only mechanical (``mechanical.same``): there
    is nothing for the judge to read.

    The brief took ``statement`` from the file, so the judge has to see which
    lines moved, not the file's whole new condensation (it called 51 of 51
    changes material). Only the sections that differ are shown; the earlier
    text is still held under its content hash.
    """
    now = lookup.hashes(conn, file)
    if before and _mechanical_text(
        conn, file.partition("/")[2], before, now, brief
    ):
        return None
    kept = list(now)
    gone = []
    for digest in before:
        if digest in kept:
            kept.remove(digest)
        else:
            gone.append(digest)
    added = _bodies(conn, kept)  # what is left of the current ones is new
    removed = _bodies(conn, gone)
    head = f"--- {file} (the summary took from it: {statement}) ---\n"
    if not before:
        return (
            head
            + "BEFORE: (the earlier text was not kept)\nAFTER:\n"
            + (_clip("\n".join(_bodies(conn, now)), _SPAN))
        )
    old, new = "\n".join(removed).splitlines(), "\n".join(added).splitlines()
    places = difflib.SequenceMatcher(None, old, new, autojunk=False)
    groups = list(places.get_grouped_opcodes(_AROUND))
    diff = "\n".join(
        difflib.unified_diff(old, new, "before", "after", lineterm="", n=3)
    )
    return (
        head
        + "BEFORE:\n"
        + _fit([_lines(old, g[0][1], g[-1][2]) for g in groups], "(nothing)")
        + "\nAFTER:\n"
        + _fit(
            [_lines(new, g[0][3], g[-1][4]) for g in groups],
            "(the file is gone)",
        )
        + "\nDIFF:\n"
        + _fit(re.split(r"\n(?=@@ )", diff), "(nothing)")
    )


def _lines(lines: Sequence[str], start: int, stop: int) -> str:
    return "\n".join(lines[start:stop])


def _fit(places: Sequence[str], empty: str) -> str:
    """The changed places of a section that fit ``_SPAN``, whole ones only.

    A section can be far longer than the limit with one line changed, so the
    judge gets the lines around each change, never the head of the section.
    The first place is always shown (cut if it alone is too long); the rest
    are counted when they do not fit.
    """
    shown, size = [], 0
    for place in places:
        if shown and size + len(place) > _SPAN:
            break
        shown.append(_clip(place, _SPAN))
        size += len(place)
    if not shown:
        return empty
    left = len(places) - len(shown)
    more = f"\n[...{left} more changed places not shown]" if left else ""
    return "\n[...]\n".join(shown) + more


def _file_text(conn: sqlite3.Connection, hashes: Sequence[str]) -> str | None:
    """A file as its sections held it; ``None`` if one is lost or not text."""
    pieces = []
    for digest in hashes:
        row = conn.execute(
            "SELECT body FROM contents WHERE content_hash = ?", (digest,)
        ).fetchone()
        if row is None:
            return None
        pieces.append(bytes(row["body"]))
    try:
        return b"".join(pieces).decode("utf-8")
    except UnicodeDecodeError:
        return None


def _mechanical_text(
    conn: sqlite3.Connection,
    path: str,
    before: Sequence[str],
    now: Sequence[str],
    brief: str,
) -> bool:
    old, new = _file_text(conn, before), _file_text(conn, now)
    return (
        old is not None
        and new is not None
        and mechanical.same(path, old, new, brief)
    )


def _bodies(conn: sqlite3.Connection, hashes: Sequence[str]) -> list[str]:
    """The stored text of each content hash, in order; a lost one is skipped."""
    out = []
    for digest in hashes:
        row = conn.execute(
            "SELECT body FROM contents WHERE content_hash = ?", (digest,)
        ).fetchone()
        if row is not None:
            out.append(bytes(row["body"]).decode("utf-8", errors="replace"))
    return out


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "\n[...cut]"


def _change(
    conn: sqlite3.Connection,
    node_id: int,
    model_name: str,
    brief: sqlite3.Row,
) -> tuple[str, bool]:
    """What changed in a leaf since its brief, as the judge reads it.

    The research judge was shown the summary and the CHANGE, not the whole
    topic: asked about everything, a judge re-reviews the summary instead of
    the edit. A member is a file version (its URI), so a changed file reads
    as its new version added and its old one removed. A brief that recorded
    no members falls back to the whole current content.

    A file whose change is only mechanical (``_mechanical_files``) is left
    out; the flag says nothing else is left, so no judge is needed.
    """
    stored = brief["members"]
    now = briefs.reduce_input(conn, node_id, model_name)
    before = set(json.loads(stored)) if isinstance(stored, str) else set()
    if not before:
        return now.rendered, False
    current = set(now.uris)
    done = _mechanical_files(conn, node_id, brief, before, current)
    added = [
        (label, text)
        for label, text, uri in zip(
            now.labels,
            now.texts,
            _row_uris(conn, node_id, model_name),
            strict=True,
        )
        if uri not in before and uri not in done
    ]
    gone = sorted(before - current - done)
    removed = conn.execute(
        "SELECT s.path AS path, d.text AS text FROM sections s "
        "JOIN condensations d ON d.content_hash = s.content_hash "
        "AND d.model_name = ? "
        "WHERE s.uri IN (SELECT value FROM json_each(?)) ORDER BY s.uri, s.id",
        (model_name, json.dumps(gone)),
    ).fetchall()
    parts = []
    if added:
        parts.append("ADDED OR CHANGED:\n\n" + briefs.labeled(added))
    if removed:
        parts.append(
            "REMOVED:\n\n"
            + briefs.labeled((row["path"], row["text"]) for row in removed)
        )
    if not parts and done:
        return "", True
    return "\n\n".join(parts) or now.rendered, False


def _mechanical_files(
    conn: sqlite3.Connection,
    node_id: int,
    brief: sqlite3.Row,
    before: set[str],
    current: set[str],
) -> set[str]:
    """The file versions, old and new, of changes that are only mechanical.

    A changed file is paired with the version the brief was written from (same
    source and path) and both are read back whole from their section hashes.
    Nothing is decided unless the leaf's membership otherwise stands: a file
    version it still holds must hold the same sections, or a section moved
    here and the judge has to read the whole leaf.
    """
    try:
        files = json.loads(brief["files"])
    except (TypeError, ValueError):
        return set()
    if not files or any(uri not in files for uri in before):
        return set()
    held = Counter(
        (row["uri"], row["content_hash"])
        for row in conn.execute(
            "SELECT s.uri AS uri, s.content_hash AS content_hash "
            "FROM node_members m JOIN sections s ON s.id = m.section_id "
            "WHERE m.node_id = ?",
            (node_id,),
        )
        if row["uri"] in before
    )
    if held != Counter(
        (uri, digest)
        for uri in before & current
        for digest in files[uri]["held"]
    ):
        return set()
    old_by_key = {
        (files[uri]["source"], files[uri]["path"]): uri
        for uri in before - current
    }
    done: set[str] = set()
    for row in conn.execute(
        "SELECT DISTINCT uri, source, path FROM sections WHERE uri IN "
        "(SELECT value FROM json_each(?))",
        (json.dumps(sorted(current - before)),),
    ).fetchall():
        old = old_by_key.get((row["source"], row["path"]))
        if old is None:
            continue
        new_hashes = [
            r["content_hash"]
            for r in conn.execute(
                "SELECT content_hash FROM sections WHERE uri = ? "
                "ORDER BY ordinal, id",
                (row["uri"],),
            )
        ]
        if _mechanical_text(
            conn, row["path"], files[old]["file"], new_hashes, brief["text"]
        ):
            done |= {old, row["uri"]}
    return done


def _row_uris(
    conn: sqlite3.Connection, node_id: int, model_name: str
) -> list[str]:
    """Each reduce-input row's URI, in the order ``reduce_input`` reads them."""
    return [
        row["uri"]
        for row in conn.execute(
            "SELECT s.uri AS uri FROM node_members m "
            "JOIN sections s ON s.id = m.section_id "
            "JOIN condensations d ON d.content_hash = s.content_hash "
            "AND d.model_name = ? WHERE m.node_id = ? ORDER BY s.uri, s.id",
            (model_name, node_id),
        )
    ]


def _judge(
    completion: Completion,
    model: dict[str, object],
    template: str,
    topic: _Topic,
    spent: list[tuple[int, int]],
) -> str | None:
    """The panel's majority verdict, or ``None`` if every member abstained."""
    content = template.replace("{source}", topic.source).replace(
        "{summary}", topic.summary
    )
    request = CompletionRequest(
        model=_capped(model), system="", content=content
    )
    votes: list[str] = []
    for _ in range(BEST_OF):
        vote = _vote(completion, request, spent)
        if vote is not None:
            votes.append(vote)
        if any(votes.count(v) > BEST_OF // 2 for v in votes):
            break  # two alike are the median whatever the third says
    return _majority(votes) if votes else None


def _vote(
    completion: Completion,
    request: CompletionRequest,
    spent: list[tuple[int, int]],
) -> str | None:
    """One panel member, re-asked once; ``None`` rather than a guessed verdict.

    Abstaining costs a vote, defaulting to ``none`` costs the cascade: a false
    ``none`` silently suppresses a real climb, which is the dangerous direction.

    ``spent`` collects what each attempt cost, retries and abstentions
    included — this op issues BEST_OF votes per changed leaf and re-asks on a
    bad reply, so it is the most expensive stage in a run and must report what
    it spends.
    """
    for _ in range(1 + _RETRIES):
        result = completion.complete(request)
        spent.append((result.usage.input_tokens, result.usage.output_tokens))
        verdict = _verdict(result.text)
        if verdict is not None:
            return verdict
    return None


def _verdict(text: str) -> str | None:
    """The reply's LEADING word, if it is a verdict at all.

    The prompt asks for one word and the model answers in prose half the time.
    Substring matching over prose reads the prompt's own vocabulary back:
    "none - not a major change" scores major. The first word is the answer; the
    rest is explanation.
    """
    head = text.strip().split(maxsplit=1)
    if not head:
        return None
    word = head[0].strip(string.punctuation).lower()
    return word if word in _VERDICTS else None


def _capped(model: dict[str, object]) -> dict[str, object]:
    """The judge's model with a verdict-sized output cap.

    claude-code does not take it, on purpose: the CLI's only cap
    (``CLAUDE_CODE_MAX_OUTPUT_TOKENS``) turns a reply that outgrows it into an
    error with no text. The tokens that outgrew it were thinking, which the
    claude-code client now switches off (``effort="low"``), so a verdict is a
    few tokens there without a cap.
    """
    params = model.get("params")
    base = dict(params) if isinstance(params, dict) else {}
    return {**model, "params": {**base, "max_tokens": _JUDGE_MAX_TOKENS}}


def _majority(verdicts: Sequence[str]) -> str:
    ranked = sorted(verdicts, key=lambda v: _RANK[v])
    return ranked[len(ranked) // 2]


def _record(
    conn: sqlite3.Connection,
    tree: str,
    topic: _Topic,
    verdict: str | None,
    gate: str,
) -> None:
    if verdict is None:  # the whole panel abstained: loud, not silent
        record(conn, tree, topic.node_id, "unparseable", "abstained")
        return  # unjudged, so a re-run must try again: no marker
    if topic.used:
        # judged against these versions of its looked-up files; a material
        # change also rewrites the leaf itself, its members being unchanged
        lookup.settle_uses(conn, topic.node_id)
        if verdict not in _NOTHING:
            briefs.mark_stale(conn, topic.node_id)
    elif verdict in _NOTHING:
        # the members changed and the brief still says it (``none``: the judge
        # read the change, ``mechanical``: the gate did): keep the text and
        # move it to the new members, so nothing is owed a rewrite
        briefs.adopt(conn, topic.node_id, topic.signature)
        stored = briefs.get(conn, topic.node_id)
        if stored is not None:
            store_brief(conn, topic.node_id, stored["text"], topic.signature)
    else:
        briefs.mark_judged(conn, topic.node_id, topic.signature)
    if verdict in _NOTHING:
        record(conn, tree, topic.node_id, verdict, "skipped", gate=gate)
        return
    climbed_to = _climb(conn, topic.node_id, _REACH[verdict])
    _bump_drift(conn, tree, _DRIFT[verdict])
    record(conn, tree, topic.node_id, verdict, "propagated", climbed_to, gate)


def _climb(conn: sqlite3.Connection, node_id: int, reach: int) -> int | None:
    """Mark ancestor briefs stale up to ``reach`` levels; return the top."""
    current = node_id
    climbed_to: int | None = None
    for _ in range(reach):
        parent = _parent_of(conn, current)
        if parent is None:
            break
        briefs.mark_stale(conn, parent)
        climbed_to = _level_of(conn, parent)
        current = parent
    return climbed_to


def _parent_of(conn: sqlite3.Connection, node_id: int) -> int | None:
    row = conn.execute(
        "SELECT parent_id FROM node_children WHERE child_id = ?", (node_id,)
    ).fetchone()
    return int(row["parent_id"]) if row is not None else None


def _level_of(conn: sqlite3.Connection, node_id: int) -> int:
    row = conn.execute(
        "SELECT level FROM nodes WHERE id = ?", (node_id,)
    ).fetchone()
    return int(row["level"])


def _bump_drift(conn: sqlite3.Connection, tree: str, amount: int) -> None:
    conn.execute(
        "INSERT INTO tree_batch(tree, batch, drift) VALUES (?, 0, ?) "
        "ON CONFLICT(tree) DO UPDATE SET drift = drift + ?",
        (tree, amount, amount),
    )


OPS["propagate"] = propagate
