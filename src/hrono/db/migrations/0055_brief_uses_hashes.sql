-- A used file's content hashes as the brief read them, beside the signature
-- that only signs them. When the file changes, `propagate` shows the judge the
-- sections that differ and their diff, and the earlier text is still held under
-- these hashes (`contents`). Rows written before this version are filled by the
-- Python step registered for it in `db/backfill.py`.
ALTER TABLE brief_uses ADD COLUMN hashes TEXT NOT NULL DEFAULT '';
