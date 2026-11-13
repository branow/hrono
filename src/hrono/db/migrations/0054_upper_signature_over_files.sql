-- An upper brief's member signature stops hashing the model-written text of
-- the relations beside it and signs the relations' files and their content
-- hashes instead (`summarize/briefs.py`, `_relations`). Rows written under the
-- old formula are re-signed by the Python step registered for this version in
-- `db/backfill.py`, so a stored tree does not see every upper go stale from the
-- new formula alone. The SQL itself changes no shape.
SELECT 1;
