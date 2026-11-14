"""What it changed counts the topics the tree still has, once."""

from pathlib import Path

from hrono.db import journal
from hrono.db.database import open_database
from hrono.server import changed

TREE = "default"


def test_a_retired_topic_is_not_counted_over_the_topics_the_tree_has(
    tmp_path: Path,
) -> None:
    conn = open_database(tmp_path / "hrono.db")
    with conn:
        conn.execute(
            "INSERT INTO nodes(id, tree, level, label, created_at) "
            "VALUES (1, ?, 0, 0, 't'), (2, ?, 0, 1, 't')",
            (TREE, TREE),
        )
    with journal.recording("run_a"), conn:
        conn.execute("DELETE FROM nodes WHERE id = 2")
        conn.execute(
            "INSERT INTO nodes(id, tree, level, label, created_at) "
            "VALUES (3, ?, 0, 2, 't')",
            (TREE,),
        )

    seen = changed.changed(conn, "run_a", TREE)

    assert seen is not None
    assert (len(seen.topics), seen.count("retired")) == (2, 1)
    assert (seen.touched, seen.total) == (1, 2)
    conn.close()
