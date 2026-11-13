-- The files a leaf brief was written from, as content hashes, so a later sync
-- can compare a changed file with the one the brief read and say, without a
-- model, that a format, import-order or typing change left it alone
-- (`summarize/mechanical.py`). Briefs written before this are filled by the
-- Python step registered for it in `db/backfill.py`.
ALTER TABLE briefs ADD COLUMN files TEXT NOT NULL DEFAULT '{}';

-- Which gate decided a verdict: `ast-equal` (no model) or `judge`.
ALTER TABLE update_log ADD COLUMN gate TEXT NOT NULL DEFAULT '';
