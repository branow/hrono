# A sync leaves a changed leaf neither judged nor re-briefed

- Seen: `docs/evaluations/2026-11-incremental/README.md:98-104` (H2b). In
  steps 7, 12 and 14 the leaf holding `src/streamlink_cli/main.py` got 4
  sections with new content hashes; its brief was not rewritten, no verdict
  was logged, and its `member_signature` did not move.
- Expected: every topic with changed members is judged or re-briefed.
- Cause not investigated. A guess to check first: `node_members` still
  points at the old section rows, so `briefs.member_signature`
  (`src/hrono/summarize/briefs.py:26`) signs the old hashes.
- Impact: the brief keeps describing old code, silently.

(po 2026-11-13: folded into E068 ticket 1)
