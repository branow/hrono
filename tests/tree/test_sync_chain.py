"""One op brings a tree up to date, in the order the stages require."""

import itertools
import json
import time
from array import array
from collections.abc import Iterator
from pathlib import Path

import pytest

from hrono import pins
from hrono.cluster import repair as repair_module
from hrono.cluster import store as cluster_store
from hrono.cluster.monitor import baseline, capture_baseline, monitor
from hrono.db.database import Database
from hrono.health import upgrade
from hrono.ingest.identity import content_hash
from hrono.jobs import store
from hrono.jobs.model import Job, to_job
from hrono.jobs.ops import Handler
from hrono.jobs.stages import StageFailed
from hrono.jobs.worker import Worker, enqueue
from hrono.llm.client import (
    CompletionRequest,
    CompletionResult,
    Interrupted,
    LLMError,
    Usage,
)
from hrono.paths import cache_root
from hrono.registry import store as registry_store
from hrono.registry.collections.sources import SOURCES
from hrono.server.outcome import read
from hrono.summarize import briefs, review
from hrono.tree import changes, sync_chain
from hrono.tree.maintain import maintain
from hrono.tree.sync_chain import sync
from tests import world
from tests.context import job_context
from tests.tree.test_update import (
    edit,
    fake_build,
    fake_encoder,
    make_repo,
    register,
)

TREE = "default"


class Judge:
    """A completion that tells a judge prompt from a brief prompt.

    Brief replies are NUMBERED on purpose: a regenerated brief must be
    distinguishable from one that was left alone, and a fake that always
    returns the same sentence makes "did this stage run?" unanswerable.
    """

    def __init__(self, verdict: str = "major") -> None:
        self.verdict = verdict
        self.calls = 0
        self.briefs = 0

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.calls += 1
        if "S " in request.content and " M " in request.content:
            return CompletionResult(self.verdict, Usage(1, 1))
        self.briefs += 1
        return CompletionResult(
            f"This topic covers the module's API, revision {self.briefs}.",
            Usage(10, 4),
        )


def _job(op: str) -> Job:
    return Job(
        id=op,
        parent_id=None,
        tree=TREE,
        op=op,
        scope={},
        status="running",
        error=None,
        created_at="t",
        updated_at="t",
    )


@pytest.fixture(scope="module")
def _world(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """The tree `maintain` builds over the repo, built once."""
    root = tmp_path_factory.mktemp("world")
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(root)
        url = make_repo(root / "src-repo")
        database = Database.at(root / "hrono.db")
        with database.connect() as conn, conn:
            register(conn, url)
            registry_store.insert(
                conn,
                "prompts",
                "judge",
                json.dumps(
                    {
                        "name": "judge",
                        "role": "judge",
                        "template": "S {source} M {summary}",
                    }
                ),
                None,
                "t",
            )
        maintain(
            _job("maintain"),
            job_context(database, root),
            encoder_for=fake_encoder,
            client=Judge(),
            build=fake_build,
        )
        database.close()
    return root, world.snapshot(root, tmp_path_factory.mktemp("copy"))


@pytest.fixture
def tmp_path(_world: tuple[Path, Path]) -> Path:
    """Shadows pytest's: every test here starts in the built world."""
    root, copy = _world
    return world.restore(copy, root)


@pytest.fixture
def built(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Database, Path]]:
    monkeypatch.chdir(tmp_path)
    database = Database.at(tmp_path / "hrono.db")
    yield database, tmp_path / "src-repo"
    database.close()


def _uncondensed(db: Database) -> int:
    with db.connect() as conn:
        return int(
            conn.execute(
                "SELECT COUNT(*) FROM node_members m "
                "JOIN sections s ON s.id = m.section_id "
                "WHERE NOT EXISTS (SELECT 1 FROM condensations d "
                "                  WHERE d.content_hash = s.content_hash)"
            ).fetchone()[0]
        )


def _run(db: Database, tmp_path: Path, client: object) -> object:
    return sync(
        _job("sync-tree"),
        job_context(db, tmp_path),
        encoder_for=fake_encoder,
        client=client,
        core_labeler=lambda vectors: [0] * len(vectors),
    )


def test_a_changed_file_leaves_the_tree_up_to_date(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # the whole point: after ONE command the map reflects the new code.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")

    before = _upper_briefs(db)
    leaves_before = _leaf_briefs(db)

    _run(db, tmp_path, Judge())

    after = _upper_briefs(db)
    assert _uncondensed(db) == 0  # nothing unsummarised
    # propagate MARKS ONLY — it is brief-upper that repairs what it marked. If
    # that stage never runs the chain leaves ancestors known to be wrong,
    # flagged as wrong, and still serving their old text.
    assert after != before  # an ancestor's brief was actually regenerated
    assert all(row["stale"] == 0 for row in after.values())  # marks cleared
    with db.connect() as conn:
        measured = conn.execute(
            "SELECT COUNT(*) FROM misfit WHERE tree = ?", (TREE,)
        ).fetchone()[0]
    assert measured > 0  # monitor ran and stored what it measured
    # and the changed leaf itself was re-briefed, not only its ancestors
    assert _leaf_briefs(db) != leaves_before


def test_a_leaf_whose_sections_changed_is_judged_and_re_briefed(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # incremental eval H2b read a leaf's re-minted section ids as new content;
    # the other side is pinned here: a leaf whose sections get NEW content
    # hashes is judged, its signature moves and its brief is rewritten
    db, origin = built
    with db.connect() as conn:
        leaf = int(
            conn.execute(
                "SELECT m.node_id FROM node_members m "
                "JOIN sections s ON s.id = m.section_id "
                "WHERE s.path = 'f0.txt'"
            ).fetchone()[0]
        )
        sign = briefs.get(conn, leaf)["member_signature"]
        text = briefs.get(conn, leaf)["text"]
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")

    _run(db, tmp_path, Judge())

    with db.connect() as conn:
        row = briefs.get(conn, leaf)
        judged = conn.execute(
            "SELECT COUNT(*) FROM update_log WHERE node_id = ?", (leaf,)
        ).fetchone()[0]
    assert judged == 1
    assert row["member_signature"] != sign
    assert row["text"] != text


class TalkingBack(Judge):
    """Answers every brief with the model talking to the caller."""

    def complete(self, request: CompletionRequest) -> CompletionResult:
        reply = super().complete(request)
        if reply.text.startswith("This topic"):
            return CompletionResult(
                "There's no task here: paste the file and I'll summarise it.",
                Usage(5, 5),
            )
        return reply


def test_a_talk_back_brief_is_retried_once_then_left_over_no_change_syncs(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, _origin = built
    with db.connect() as conn:
        leaf = int(
            conn.execute("SELECT MIN(node_id) FROM briefs").fetchone()[0]
        )
    with db.write() as conn:  # owed a rewrite, as a minor change leaves it
        conn.execute("UPDATE briefs SET stale = 1 WHERE node_id = ?", (leaf,))
    talking = TalkingBack("none")  # the judge marks no upper stale

    for _ in range(3):
        _run(db, tmp_path, talking)

    assert talking.briefs == 2  # the one retry inside the call, then none
    with db.connect() as conn:
        row = briefs.get(conn, leaf)
        assert row["flagged"] == "talks-to-the-caller"
        assert leaf in {i[0] for i in briefs.unusable_in(conn, TREE)}


def test_the_result_says_what_the_run_did(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # one verb over six stages is a black box unless it reports.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")

    outcome = _run(db, tmp_path, Judge())

    # every stage that makes a judgement contributes its counts
    assert set(outcome) == {
        "changed",
        "forced",
        "parked",
        "judged",
        "propagated",
        "skipped",
        "mechanical",
        "abstained",
        "misfit_rate",
        "above_baseline",
        "repaired",
        # what the stages AFTER repair put back: a split retires a topic and
        # makes two in its place, and unless the run briefs and re-parents
        # them they are left beside the tree, under no root
        "adopted",
        "settle_due",
        "incomplete",
        # what the run did to the map, and each stage with its time
        "tree",
        "stages",
    }
    assert [stage["op"] for stage in outcome["stages"]] == [
        "update",
        "embed",  # the condensations, so the monitor measures the new space
        "monitor",
        "repair",  # sections: split, migrate, dissolve, before any brief
        "propagate",
        "brief",
        "brief-upper",
        "embed",  # the briefs, which a topic changing parent compares
        "repair",  # topics: a topic changing parent
        "adopt",
        "embed",
        "health",
    ]
    assert all(stage["seconds"] >= 0 for stage in outcome["stages"])
    assert outcome["incomplete"] is False
    assert outcome["changed"] is True  # a file really did change
    assert set(outcome["repaired"]) == {
        "dissolved",
        "split",
        "migrated",
        "freed",
        "reparented",
        "pinned",
        "removed",
    }


def test_settle_is_reported_never_run(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # hrono does not spend money unasked: the churn trigger INFORMS.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    with db.connect() as conn, conn:  # force the trigger well past threshold
        conn.execute(
            "INSERT INTO tree_batch(tree, batch, drift) VALUES (?, 0, 9999) "
            "ON CONFLICT(tree) DO UPDATE SET drift = 9999",
            (TREE,),
        )
    before = _node_ids(db)

    outcome = _run(db, tmp_path, Judge())

    assert outcome["settle_due"] is True  # the trigger fired ...
    assert _node_ids(db) == before  # ... and nothing re-clustered on its own


def _leaf_briefs(db: Database) -> dict[int, str]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT b.node_id AS id, b.text AS text FROM briefs b "
            "JOIN nodes n ON n.id = b.node_id "
            "WHERE n.tree = ? AND n.level = 0",
            (TREE,),
        ).fetchall()
    return {int(r["id"]): str(r["text"]) for r in rows}


def _upper_briefs(db: Database) -> dict[int, dict[str, object]]:
    """Each non-leaf brief's text and stale flag, to compare across a run."""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT b.node_id AS id, b.text AS text, b.stale AS stale, "
            "b.member_signature AS sig FROM briefs b "
            "JOIN nodes n ON n.id = b.node_id "
            "WHERE n.tree = ? AND n.level > 0",
            (TREE,),
        ).fetchall()
    return {
        int(r["id"]): {"text": r["text"], "stale": r["stale"], "sig": r["sig"]}
        for r in rows
    }


def _node_ids(db: Database) -> list[int]:
    with db.connect() as conn:
        return sorted(
            int(r["id"]) for r in conn.execute("SELECT id FROM nodes")
        )


def test_a_failing_stage_names_itself_and_leaves_the_rest_committed(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # a stage that raises must fail the job, not be swallowed, and the stages
    # already committed must stay committed.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")

    class Exploding:
        def __init__(self) -> None:
            self.calls = 0

        def complete(self, request: CompletionRequest) -> CompletionResult:
            self.calls += 1
            if "S " in request.content and " M " in request.content:
                raise RuntimeError("the judge exploded")
            return CompletionResult("a brief body here", Usage(1, 1))

    with pytest.raises(StageFailed, match="the judge exploded") as failed:
        _run(db, tmp_path, Exploding())

    # the failure names its stage and carries the stages that finished
    assert failed.value.stage == "propagate"
    assert [s["op"] for s in failed.value.outcome["stages"]] == [
        "update",
        "embed",
        "monitor",
        "repair",
    ]

    # update and condense ran before propagate and their work survives
    assert _uncondensed(db) == 0


def test_propagate_runs_before_the_leaf_is_re_briefed(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # the order is the whole reason this is one op. `propagate` judges a leaf's
    # NEW content against its STORED brief; re-briefing first rewrites that
    # brief with the current signature, so nothing is ever judged and no
    # ancestor is ever marked stale — the upper levels keep describing content
    # that changed underneath them, silently.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    judge = Judge()

    outcome = _run(db, tmp_path, judge)

    assert outcome["judged"] > 0  # something was actually judged


def test_repair_is_reached(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # repair is the stage that acts on what monitor measured; deleting it from
    # the chain changed nothing any test could see.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    reached: list[int] = []

    def labeler(vectors: object) -> list[int]:
        reached.append(len(vectors))  # type: ignore[arg-type]
        return [0] * len(vectors)  # type: ignore[arg-type]

    sync(
        _job("sync-tree"),
        job_context(db, tmp_path),
        encoder_for=fake_encoder,
        client=Judge(),
        core_labeler=labeler,
    )

    with db.connect() as conn:
        rate_rows = conn.execute(
            "SELECT COUNT(*) FROM misfit WHERE tree = ?", (TREE,)
        ).fetchone()[0]
    assert rate_rows > 0  # monitor fed repair something to act on


def test_a_declining_judge_makes_the_run_incomplete(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # a whole-panel abstention is reachable and must be reported. One verb
    # over six stages must say when it did less than it was asked.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")

    outcome = _run(db, tmp_path, Judge(verdict="I cannot determine that"))

    assert outcome["abstained"] > 0
    assert outcome["incomplete"] is True


class Writing(Judge):
    """A judge that counts the briefs it wrote for topics of sections."""

    def __init__(self) -> None:
        super().__init__()
        self.leaves = 0

    def complete(self, request: CompletionRequest) -> CompletionResult:
        judged = "S " in request.content and " M " in request.content
        if not judged and "=== f" in request.content:
            self.leaves += 1
        return super().complete(request)


def test_a_topic_a_sync_splits_is_briefed_once(
    built: tuple[Database, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # repair split a topic AFTER its brief was written, so the brief went with
    # the retired topic and its halves were briefed again: 384 calls on a
    # webERP sync. Each topic that stands is briefed exactly once.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    split = repair_module.split
    monkeypatch.setattr(repair_module, "MAX_CAP", 2)
    monkeypatch.setattr(
        repair_module, "split", lambda *a, **k: split(*a, over=2, **k)
    )
    judge = Writing()

    outcome = sync(
        _job("sync-tree"),
        job_context(db, tmp_path),
        encoder_for=fake_encoder,
        client=judge,
        core_labeler=lambda vectors: [0] + [1] * (len(vectors) - 1),
    )

    assert outcome["repaired"]["split"] > 0
    with db.connect() as conn:
        leaves = conn.execute(
            "SELECT COUNT(*) FROM nodes WHERE level = 0"
        ).fetchone()[0]
    assert judge.leaves == leaves  # each topic that stands, written once


def test_repair_acts_on_what_it_finds(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # repair is the stage that ACTS on what monitor measured. A healthy little
    # tree gives it nothing to do, so deleting it from the chain was invisible;
    # this plants a cluster it must dissolve (below two members) and asserts it
    # is gone afterwards.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    with db.connect() as conn, conn:
        victim = conn.execute(
            "SELECT m.section_id AS s, m.node_id AS n FROM node_members m "
            "JOIN nodes o ON o.id = m.node_id WHERE o.level = 0 LIMIT 1"
        ).fetchone()
        lonely = cluster_store.add_leaf_node(
            conn, TREE, [(int(victim["s"]), False, None)]
        )
        conn.execute(
            "DELETE FROM node_members WHERE node_id = ? AND section_id = ?",
            (int(victim["n"]), int(victim["s"])),
        )
    assert lonely in _node_ids(db)

    _run(db, tmp_path, Judge())

    assert lonely not in _node_ids(db)  # dissolved, its member re-placed


def test_a_run_over_an_unchanged_corpus_says_nothing_changed(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # "succeeded" is not an answer to "did anything happen?".
    db, _origin = built

    outcome = _run(db, tmp_path, Judge())

    assert outcome["changed"] is False


def _unembedded_condensations(conn: object) -> int:
    texts = conn.execute("SELECT text FROM condensations").fetchall()  # type: ignore[attr-defined]
    return sum(
        1
        for row in texts
        if conn.execute(  # type: ignore[attr-defined]
            "SELECT 1 FROM embeddings WHERE content_hash = ?",
            (content_hash(row["text"].encode("utf-8")),),
        ).fetchone()
        is None
    )


def test_a_tree_built_today_synced_twice_unchanged_calls_no_model(
    built: tuple[Database, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # the first sync after a build places by condensation vectors the build
    # never embedded; if it moved anything it would rewrite briefs for a source
    # that did not change, and the second would move the next misfit
    db, _origin = built
    judge = Judge()
    with db.connect() as conn, conn:
        # a tree built before condensations were embedded
        for row in conn.execute("SELECT text FROM condensations").fetchall():
            conn.execute(
                "DELETE FROM embeddings WHERE content_hash = ?",
                (content_hash(row["text"].encode("utf-8")),),
            )

    # the toy's vectors are all alike, so nothing would move either way; what
    # is checked is that the monitor (and the baseline it captures) and repair
    # read the condensations' space, not the one the last embed replaces
    unembedded: list[int] = []

    def measured(job: Job, context: object) -> object:
        with db.connect() as conn:
            unembedded.append(_unembedded_condensations(conn))
        return monitor(job, context)

    monkeypatch.setattr(sync_chain, "monitor", measured)
    for _ in range(2):
        outcome = _run(db, tmp_path, judge)

        assert outcome["changed"] is False
        assert judge.calls == 0
    assert unembedded == [0, 0]


def _vectored(db: Database, nodes: dict[int, int], hold_back: int) -> None:
    """Give each section's condensation the unit vector of ``nodes[node]``
    (its topic's direction), except one left unembedded: the sync that finds
    it is the first after an upgrade. The folder vector is the same for all."""
    with db.connect() as conn, conn:
        rows = conn.execute(
            "SELECT m.node_id AS node, c.text AS text FROM node_members m "
            "JOIN sections s ON s.id = m.section_id "
            "JOIN condensations c ON c.content_hash = s.content_hash"
        ).fetchall()
        for index, row in enumerate(rows):
            digest = content_hash(row["text"].encode("utf-8"))
            conn.execute(
                "DELETE FROM embeddings WHERE content_hash = ?", (digest,)
            )
            if index == hold_back:
                continue
            vector = array("f", [0.0] * 8)
            vector[nodes[row["node"]]] = 1.0
            conn.execute(
                "INSERT INTO embeddings VALUES (?, 'emb', 8, ?, 't')",
                (digest, vector.tobytes()),
            )


def test_a_baseline_taken_on_raw_vectors_is_measured_again_after_an_upgrade(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # every tree synced before the upgrade holds a baseline taken on raw
    # vectors; kept, the next unchanged sync compares the condensation space
    # to it, trips settle and pays calls. The tree has a REAL misfit (a
    # section filed under a topic that points the other way), so a baseline
    # that is kept makes the rate read as above it.
    db, _origin = built
    planted = 1e-9
    _vectored(db, {1: 1, 2: 0, 3: 0}, hold_back=8)
    with db.connect() as conn, conn:
        capture_baseline(conn, TREE, planted)
        stray = conn.execute(
            "SELECT section_id FROM node_members WHERE node_id = 1 LIMIT 1"
        ).fetchone()[0]
        conn.execute(
            "UPDATE node_members SET node_id = 2 WHERE section_id = ?",
            (stray,),
        )
    judge = Judge()

    first = _run(db, tmp_path, judge)
    with db.connect() as conn:
        assert baseline(conn, TREE) != planted
    second = _run(db, tmp_path, judge)

    assert first["misfit_rate"] > 0
    assert first["settle_due"] is False
    assert second["settle_due"] is False


def test_a_tree_stored_before_the_topic_rule_gets_a_fresh_baseline_once(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # a tree stored before topics were placed by brief and folders holds a
    # baseline measured in the old space: kept, the rule change alone would
    # read as drift and trip settle. The first sync measures it afresh, says
    # so, and the next one leaves it alone.
    db, _origin = built
    planted = 1e-9
    with db.connect() as conn, conn:
        capture_baseline(conn, TREE, planted)
        conn.execute("UPDATE tree_batch SET topic_space = 0")
    judge = Judge()

    first = _run(db, tmp_path, judge)
    with db.connect() as conn:
        measured = baseline(conn, TREE)
        entered = conn.execute("SELECT topic_space FROM tree_batch").fetchone()
    with db.connect() as conn, conn:
        capture_baseline(conn, TREE, planted)
    _run(db, tmp_path, judge)
    with db.connect() as conn:
        kept = baseline(conn, TREE)

    assert measured != planted
    assert entered[0] == 1
    assert kept == planted  # not measured again: only the first sync does
    assert first["settle_due"] is False
    assert judge.calls == 0


def _attached(db: Database, child: int) -> list[int]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT attached FROM node_children WHERE child_id = ?", (child,)
        ).fetchall()
    return [int(r["attached"]) for r in rows]


def test_only_the_switch_to_the_topic_rule_unforces_attached_edges(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # D31: on the sync that switches a stored tree to the topic rule, an edge
    # the old rule attached is recorded unforced in place; an edge attached
    # once the tree is on the rule stays attached, so every sync reviews it
    db, _origin = built
    with db.connect() as conn, conn:
        child = int(
            conn.execute(
                "SELECT c.child_id FROM node_children c "
                "JOIN nodes n ON n.id = c.parent_id WHERE n.tree = ? "
                "ORDER BY c.child_id LIMIT 1",
                (TREE,),
            ).fetchone()[0]
        )
        conn.execute(
            "UPDATE node_children SET attached = 1 WHERE child_id = ?",
            (child,),
        )

    _run(db, tmp_path, Judge())
    on_the_rule = _attached(db, child)
    with db.connect() as conn, conn:
        conn.execute("UPDATE tree_batch SET topic_space = 0")
    _run(db, tmp_path, Judge())

    assert on_the_rule == [1]
    assert _attached(db, child) == [0]


def _all_briefs(db: Database) -> dict[int, str]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT b.node_id AS id, b.text AS text FROM briefs b "
            "JOIN nodes n ON n.id = b.node_id WHERE n.tree = ?",
            (TREE,),
        ).fetchall()
    return {int(r["id"]): str(r["text"]) for r in rows}


def test_only_the_topics_a_sync_rewrote_may_change_parent(
    built: tuple[Database, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # the toy's vectors are all alike, so no topic would move either way; what
    # is checked is that the sync hands the topic repair the topics it rewrote,
    # not nothing (every misfit topic of a stored tree may then move)
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    before = _all_briefs(db)
    dirty: list[object] = []

    def spied(job: Job, context: object, **kwargs: object) -> object:
        if job.scope.get("part") == repair_module.TOPICS:
            dirty.append(job.scope.get("dirty"))
        return repair_module.repair(job, context, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(sync_chain, "repair", spied)
    _run(db, tmp_path, Judge())
    after = _all_briefs(db)
    _run(db, tmp_path, Judge())

    rewritten = sorted(n for n in after if before.get(n) != after[n])
    assert rewritten
    assert dirty == [rewritten, []]


def test_a_forced_assignment_is_counted(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    # a force-assign is the system deciding that an alien member is better than
    # an unreachable one — a real judgement call, so it must not be a silent
    # one.
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    with db.connect() as conn, conn:
        member = conn.execute(  # an UNTOUCHED file: the edit would re-place
            "SELECT m.node_id, m.section_id FROM node_members m "
            "JOIN sections s ON s.id = m.section_id "
            "WHERE s.path != 'f0.txt' LIMIT 1"
        ).fetchone()
        conn.execute(
            "UPDATE node_members SET forced = 1 WHERE node_id = ? "
            "AND section_id = ?",
            (int(member["node_id"]), int(member["section_id"])),
        )

    outcome = _run(db, tmp_path, Judge())

    assert outcome["forced"] >= 1


def _top(db: Database) -> tuple[int, int]:
    """(level, node id) of the tree's current single top."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, level FROM nodes WHERE tree = ? ORDER BY level DESC, "
            "id LIMIT 1",
            (TREE,),
        ).fetchone()
    return int(row["level"]), int(row["id"])


def test_sync_briefs_stale_uppers_above_level_one(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    """Sync rewrites a stale brief two floors up, not only at level 1.

    The op's scope defaults to level 1, so a chain calling ``brief_upper``
    bare would leave a stale or missing brief at level 2 or above (the
    root's included) marked by propagate and never rewritten by any sync.
    """
    db, _origin = built
    top_level, old_top = _top(db)
    with db.connect() as conn, conn:
        grafted = int(
            conn.execute(
                "INSERT INTO nodes(tree, level, label, created_at) "
                "VALUES (?, ?, 0, 't')",
                (TREE, top_level + 1),
            ).lastrowid
        )
        cluster_store.add_child(
            conn, grafted, old_top, attached=False, similarity=None
        )
    assert top_level + 1 >= 2  # the case under test: above the op's default

    _run(db, tmp_path, Judge())

    with db.connect() as conn:
        row = conn.execute(
            "SELECT text FROM briefs WHERE node_id = ?", (grafted,)
        ).fetchone()
    assert row is not None  # the level-2 top was briefed by the sync
    assert "revision" in str(row["text"])  # ... by a real completion call


def test_sync_adopts_a_leaf_even_when_repair_did_nothing(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    """A drain-emitted leaf must not wait for a settle to become reachable.

    The closing stages must run whether or not repair changed anything:
    gated on ``repaired["pinned"]``, a pin-free steady tree would leave a
    leaf the drain emitted under no parent, written to the export but
    unreachable from root.md, until the next settle or maintain.
    """
    from hrono.ingest.identity import Address, content_hash
    from hrono.ingest.store import insert_section, upsert_content
    from hrono.summarize import store as condensations

    db, _origin = built
    with db.connect() as conn, conn:
        leaf = int(
            conn.execute(
                "INSERT INTO nodes(tree, level, label, created_at) "
                "VALUES (?, 0, 0, 't')",
                (TREE,),
            ).lastrowid
        )
        for n in range(2):
            body = f"a freshly drained chunk number {n}".encode()
            digest = content_hash(body)
            upsert_content(conn, digest, body)
            condensations.upsert(conn, digest, "sonnet", "its essence", 1, 1)
            section = insert_section(
                conn,
                source="drained",  # not the git source: the diff must not
                # classify these fixture rows as deletions of real files
                address=Address("git", "x", f"drained/{n}.txt", "v"),
                start=0,
                end=len(body),
                content_hash=digest,
                ordinal=0,
            )
            cluster_store.add_member(
                conn, leaf, section, forced=False, similarity=None
            )

    _run(db, tmp_path, Judge())

    with db.connect() as conn:
        parent = conn.execute(
            "SELECT parent_id FROM node_children WHERE child_id = ?", (leaf,)
        ).fetchone()
        briefed = conn.execute(
            "SELECT 1 FROM briefs WHERE node_id = ?", (leaf,)
        ).fetchone()
    assert briefed is not None  # the sync briefed the new topic itself
    assert parent is not None  # ... and hung it under a parent, reachably


# --- insights: a sync keeps the passes (E059) ------------------------------

FINDING = {"findings": [{"statement": "Module 0 is read first"}]}
EXTENDED = "Extended with a finding: module 0 is read first."


_EXTENDS = itertools.count(1)  # each extended brief reads differently


class Insighter(Judge):
    """Judge and briefer, plus the insights review and extend calls.

    Keeps the order of the calls: a brief call is marked ``saw`` when the
    extended text was in what it was written from.
    """

    def __init__(self) -> None:
        super().__init__()
        self.log: list[str] = []

    def complete(self, request: CompletionRequest) -> CompletionResult:
        text = request.content
        if text.startswith("REVIEW"):
            self.log.append("review")
            return CompletionResult(json.dumps(FINDING), Usage(5, 2))
        if text.startswith("EXTEND"):
            self.log.append("extend")
            return CompletionResult(
                f"{EXTENDED} ({next(_EXTENDS)})", Usage(3, 2)
            )
        result = super().complete(request)
        if not ("S " in text and " M " in text):
            self.log.append("brief-saw" if "Extended with" in text else "brief")
        return result


def _insights(db: Database, threshold: int) -> None:
    """Switch insights on for the tree, with the role's model and prompts."""
    with db.write() as conn:
        registry_store.insert(
            conn,
            "models",
            "opus",
            json.dumps(
                {
                    "name": "opus",
                    "kind": "text",
                    "connection": "c",
                    "model": "claude",
                    "role": "insights",
                    "params": {},
                }
            ),
            None,
            "t",
        )
        for role, template in (
            ("insights-review", "REVIEW {brief} {index}"),
            ("insights-extend", "EXTEND {brief} {findings}"),
        ):
            registry_store.insert(
                conn,
                "prompts",
                role,
                json.dumps({"name": role, "role": role, "template": template}),
                None,
                "t",
            )
        registry_store.insert(
            conn,
            "trees",
            TREE,
            json.dumps(
                {
                    "name": TREE,
                    "sources": ["repo"],
                    "insights": True,
                    "insights_threshold": threshold,
                }
            ),
            None,
            "t",
        )


def _passes(db: Database) -> list[int]:
    with db.connect() as conn:
        return [
            int(r["node_id"])
            for r in conn.execute("SELECT node_id FROM insights_passes")
        ]


def _graft(db: Database, tmp_path: Path) -> None:
    """Give the tree a second upper level: the top gets a parent, briefed."""
    top_level, old_top = _top(db)
    with db.write() as conn:
        grafted = int(
            conn.execute(
                "INSERT INTO nodes(tree, level, label, created_at) "
                "VALUES (?, ?, 0, 't')",
                (TREE, top_level + 1),
            ).lastrowid
        )
        cluster_store.add_child(
            conn, grafted, old_top, attached=False, similarity=None
        )
    _run(db, tmp_path, Judge())  # writes the new top's brief


def _briefed_first(db: Database, tmp_path: Path) -> list[int]:
    """Review the tree once, as a build would, and name the topics passed."""
    _graft(db, tmp_path)
    _insights(db, 1)
    review.run(
        job_context(db, tmp_path),
        TREE,
        levels=[1, 2],
        root=True,
        client=Insighter(),
    )
    return sorted(set(_passes(db)))


def test_a_sync_reviews_again_a_reviewed_topic_it_rewrote_before_its_parent(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, origin = built
    reviewed = _briefed_first(db, tmp_path)
    assert reviewed
    with db.write() as conn:  # only the rewrite rule, never the counter
        conn.execute(
            "UPDATE registry SET config = json_set(config, "
            "'$.insights_threshold', 1000000000) WHERE collection = 'trees'"
        )
    before = len(_passes(db))
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    client = Insighter()

    outcome = _run(db, tmp_path, client)

    assert len(_passes(db)) > before  # the rewritten topic was reviewed again
    assert outcome["insights"]["reviews"] >= 1  # type: ignore[index]
    # its rewrite, then its pass, then the parent written from the result
    log = client.log
    first = log.index("review")
    assert log[first + 1] == "extend"
    assert "brief-saw" in log[first + 2 :]
    assert "brief" in log[:first]


def test_a_sync_runs_no_pass_on_a_topic_under_the_threshold(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, origin = built
    _insights(db, 10**9)
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    client = Insighter()

    outcome = _run(db, tmp_path, client)

    assert "review" not in client.log and _passes(db) == []
    assert outcome["insights"]["reviews"] == 0  # type: ignore[index]


def test_a_topic_reaching_the_threshold_on_a_sync_gets_its_first_pass(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, _origin = built
    _graft(db, tmp_path)
    _insights(db, 1)
    assert _passes(db) == []
    # nothing changed in the source: only the counter selects a pass here
    client = Insighter()

    outcome = _run(db, tmp_path, client)

    assert _passes(db) and outcome["insights"]["reviews"] >= 1  # type: ignore[index]
    assert client.log.count("review") == client.log.count("extend")
    # the level above is written from the extended brief, not the cheaper one
    assert "brief-saw" in client.log


def test_a_sync_stores_findings_for_a_pinned_reviewed_topic_and_keeps_its_brief(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, origin = built
    reviewed = _briefed_first(db, tmp_path)
    with db.write() as conn:
        for node in reviewed:
            pins.pin(conn, pins.BRIEF, node, reason="by hand")
        stored = {
            r["node_id"]: r["text"]
            for r in conn.execute("SELECT node_id, text FROM briefs")
            if r["node_id"] in reviewed
        }
        conn.execute(
            "UPDATE registry SET config = json_set(config, "
            "'$.insights_threshold', 1) WHERE collection = 'trees'"
        )
        before = conn.execute(
            "SELECT COUNT(*) FROM insights_findings"
        ).fetchone()[0]
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")

    _run(db, tmp_path, Insighter())

    with db.connect() as conn:
        after = conn.execute(
            "SELECT COUNT(*) FROM insights_findings"
        ).fetchone()[0]
        kept = {
            r["node_id"]: r["text"]
            for r in conn.execute("SELECT node_id, text FROM briefs")
            if r["node_id"] in reviewed
        }
    assert kept == stored  # byte for byte
    assert after > before  # a new pass ran and stored its findings
    with db.connect() as conn:
        skipped = {
            r["skipped"]
            for r in conn.execute(
                "SELECT skipped FROM insights_passes ORDER BY id DESC LIMIT 1"
            )
        }
    assert skipped == {"pinned"}  # ... and was not applied


def test_a_sync_with_insights_off_calls_no_insights_model(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    client = Insighter()

    outcome = _run(db, tmp_path, client)

    assert "insights" not in outcome and "review" not in client.log


class Outage(Insighter):
    """The insights provider is down: every review call fails."""

    def complete(self, request: CompletionRequest) -> CompletionResult:
        if request.content.startswith("REVIEW"):
            raise LLMError("the insights provider is down")
        return super().complete(request)


def test_a_failed_pass_stops_the_sync_and_the_next_sync_reviews_again(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, origin = built
    reviewed = _briefed_first(db, tmp_path)
    with db.write() as conn:  # only the rewrite rule, never the counter
        conn.execute(
            "UPDATE registry SET config = json_set(config, "
            "'$.insights_threshold', 1000000000) WHERE collection = 'trees'"
        )
    before = len(_passes(db))
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")

    # a provider error is not "nothing to review": the sync fails, named
    with pytest.raises(StageFailed, match="provider is down") as failed:
        _run(db, tmp_path, Outage())
    assert failed.value.stage == "brief-upper"
    assert len(_passes(db)) == before  # no pass stored for the failed call

    # the next sync, with nothing new in the source, reviews the rewritten
    # topic it could not review and writes its parent from the result
    client = Insighter()
    outcome = _run(db, tmp_path, client)

    assert len(_passes(db)) > before and reviewed
    assert outcome["insights"]["reviews"] >= 1  # type: ignore[index]
    assert "brief-saw" in client.log[client.log.index("extend") :]


def test_removing_the_source_leaves_a_sync_to_repair_the_topics(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    """A source's removal deletes its sections and nothing else: the topics
    that held them are retired by the next sync, as when a file leaves a
    repository."""
    db, _origin = built
    with db.write() as conn:
        SOURCES.on_delete(conn, "repo")  # type: ignore[misc]
        registry_store.delete(conn, "sources", "repo")
    with db.connect() as conn:
        leaves = "SELECT COUNT(*) FROM nodes WHERE tree = ? AND level = 0"
        assert conn.execute(leaves, (TREE,)).fetchone()[0] > 0
        gone = "SELECT COUNT(*) FROM sections WHERE source = 'repo'"
        assert conn.execute(gone).fetchone()[0] == 0

    outcome = _run(db, tmp_path, Judge())

    with db.connect() as conn:
        assert conn.execute(leaves, (TREE,)).fetchone()[0] == 0
    assert outcome["tree"]["topics_removed"] > 0  # type: ignore[index]


class Hangs(Judge):
    """A brief call over the marked file times out; every other call answers."""

    def __init__(self, marker: str) -> None:
        super().__init__("major")
        self.marker = marker
        self.hung = 0

    def complete(self, request: CompletionRequest) -> CompletionResult:
        judging = "S " in request.content and " M " in request.content
        condensing = "rewritten now" in request.content  # reads the file
        if not (judging or condensing) and self.marker in request.content:
            self.hung += 1
            raise Interrupted("claude-code call timed out after 300 s")
        return super().complete(request)


def test_a_topic_left_to_a_timeout_is_not_asked_again_by_adopt(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, origin = built
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")
    edit(origin, "f3.txt", "module 3 has been completely rewritten now\n")
    stuck = Hangs("f0.txt")

    outcome = _run(db, tmp_path, stuck)

    assert stuck.hung == 1  # one timeout in the sync, not one per stage
    stages = {
        s["op"]: s["result"] for s in outcome["stages"] if s["op"] == "brief"
    }
    assert stages["brief"]["topics_left"] == 1  # the run still says it
    assert stages["brief"]["briefed"] >= 1  # the other topic was written
    # the sync's own outcome sums its stages: its first line says it too
    assert outcome["topics_left"] == 1
    assert "1 topic left for the next run" in " ".join(read(outcome).did)


class Stopping(Judge):
    """Stops the worker on its second brief call, as a server stop does."""

    def __init__(self) -> None:
        super().__init__("major")
        self.worker: Worker | None = None
        self.stopped = False
        self.asked = 0

    def complete(self, request: CompletionRequest) -> CompletionResult:
        judging = "S " in request.content and " M " in request.content
        condensing = "rewritten now" in request.content
        if judging or condensing:
            return super().complete(request)
        self.asked += 1
        if self.asked > 1 and self.worker is not None:
            if not self.stopped:
                self.stopped = True
                self.worker.stop()
            raise Interrupted("stopped with the server")
        return super().complete(request)


def _ledger(db: Database, job_id: str) -> dict[str, int]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT role, COUNT(*) AS n FROM llm_calls "
            "WHERE job_id = ? AND ok = 1 GROUP BY role",
            (job_id,),
        ).fetchall()
    return {r["role"]: r["n"] for r in rows}


def test_a_sync_stopped_and_run_again_reports_the_whole_jobs_counts(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, origin = built
    for i in range(6):
        edit(origin, f"f{i}.txt", f"module {i} has been rewritten now\n")
    root = cache_root(tmp_path / "hrono.db")

    def handler(client: object) -> Handler:
        return lambda job, ctx: sync(
            job,
            ctx,
            encoder_for=fake_encoder,
            client=client,
            core_labeler=lambda vectors: [0] * len(vectors),
        )

    first = Stopping()
    worker = Worker(db, {"sync-tree": handler(first)}, cache_root=root)
    first.worker = worker
    worker.start()
    job_id = enqueue(db, "sync-tree", {}, tree=TREE)
    worker.join(timeout=60)
    assert first.stopped
    with db.connect() as conn:
        assert to_job(store.get(conn, job_id)).status == "pending"

    again = Worker(db, {"sync-tree": handler(Judge())}, cache_root=root)
    again.start()
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            with db.connect() as conn:
                job = to_job(store.get(conn, job_id))
            if job.status in ("succeeded", "failed"):
                break
            time.sleep(0.05)
    finally:
        again.stop()
        again.join(timeout=10)

    assert job.status == "succeeded", job.error
    calls = _ledger(db, job_id)
    assert calls["judge"] > 0 and calls["brief"] > 0
    result = job.result or {}
    stages = {s["op"]: s["result"] or {} for s in result["stages"]}
    # the ledger is the truth: every call of both runs, once
    topics = calls["judge"] // 2  # two alike votes are the panel's verdict
    assert result["judged"] == topics
    assert stages["propagate"]["judged"] == topics
    assert stages["brief"]["briefed"] == calls["brief"]
    assert stages["update"]["condense"]["condensed"] == calls["condense"]
    assert f"{topics} topics judged" in read(result).did
    # briefs written before the stop count too: the sync's own headline, its
    # tree diff and the ledger agree on the whole job
    with db.connect() as conn:
        since = "created_at >= (SELECT created_at FROM jobs WHERE id = ?)"
        written = conn.execute(
            f"SELECT COUNT(*) FROM briefs WHERE {since}",  # noqa: S608
            (job_id,),
        ).fetchone()[0]
        upper = conn.execute(
            "SELECT COUNT(*) FROM briefs b JOIN nodes n ON n.id = b.node_id "
            f"WHERE n.level > 0 AND b.{since}",  # noqa: S608
            (job_id,),
        ).fetchone()[0]
    assert upper > 0
    assert (
        sum(
            (s["result"] or {}).get("briefed", 0)
            for s in result["stages"]
            if s["op"] in ("brief-upper", "adopt")
        )
        == upper
    )
    assert written > 0
    assert result["tree"]["briefs_rewritten"] == written
    assert f"{written} briefs written" in read(result).did


def test_the_journal_counts_a_jobs_tree_changes_as_a_snapshot_diff_does(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, origin = built
    for i in range(6):
        edit(origin, f"f{i}.txt", f"module {i} has been rewritten now\n")
    with db.connect() as conn:
        before = changes.snapshot(conn, TREE)
    worker = Worker(
        db,
        {
            "sync-tree": lambda job, ctx: sync(
                job,
                ctx,
                encoder_for=fake_encoder,
                client=Judge(),
                core_labeler=lambda vectors: [0] * len(vectors),
            )
        },
        cache_root=cache_root(tmp_path / "hrono.db"),
    )
    worker.start()
    job_id = enqueue(db, "sync-tree", {}, tree=TREE)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            with db.connect() as conn:
                job = to_job(store.get(conn, job_id))
            if job.status in ("succeeded", "failed"):
                break
            time.sleep(0.05)
    finally:
        worker.stop()
        worker.join(timeout=10)
    assert job.status == "succeeded", job.error
    with db.connect() as conn:
        assert changes.during(conn, TREE, job_id) == changes.since(
            conn, TREE, before
        )
    assert (job.result or {})["tree"]["briefs_rewritten"] > 0


def test_a_sync_asks_for_the_answer_the_next_one_is_announced_by(
    built: tuple[Database, Path], tmp_path: Path
) -> None:
    db, origin = built
    upgrade.serve(db)
    kept = upgrade.keeper(db)
    assert kept is not None
    kept.stop()  # it only keeps the ask here
    edit(origin, "f0.txt", "module 0 has been completely rewritten now\n")

    _run(db, tmp_path, Judge())

    assert kept.working("default")
    upgrade.stop(db)
