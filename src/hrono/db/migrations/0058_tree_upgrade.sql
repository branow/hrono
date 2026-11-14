-- What the next sync would rewrite in each tree (`health/upgrade.py`), worked
-- out by the worker when the server starts or the tree changes, and read by
-- Home and Health, which never work it out themselves. `state` is a hash of
-- what the answer was worked out from: an answer whose state is not the tree's
-- today is not shown.
CREATE TABLE tree_upgrade (
    tree TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    plan TEXT NOT NULL,
    computed_at TEXT NOT NULL
);
