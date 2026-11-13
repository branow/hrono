-- Whether a tree's topics were placed by their brief AND their sections'
-- folders (`cluster/levels.py`, `level_vectors`), as sections are, rather than
-- by the brief alone. Every tree stored until now is 0: its parents were
-- chosen in the old space, so the first sync that measures it takes a new
-- baseline there and sets 1, and a topic moves only when a sync rewrote its
-- brief. A tree row created from now on is 1.
ALTER TABLE tree_batch ADD COLUMN topic_space INTEGER NOT NULL DEFAULT 1;
UPDATE tree_batch SET topic_space = 0;
