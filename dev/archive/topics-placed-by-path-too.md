# A topic is placed by its files' paths too, not by its brief alone

Decided by the user 2026-11-13: a bug, fix it.

- Today: sections cluster on `0.6·text + 0.4·folders`
  (`src/hrono/cluster/blend.py`, `docs/clustering.md:19`), but topics above
  the bottom level cluster and move on their brief vector only ("Briefs have
  no path and cluster on content only"; `cluster/levels.py` header,
  `_child_vectors` :314, `_parent_centroids` :412). Nothing about the files
  holds a topic in place, so a re-brief alone can move it.
- Seen: webERP t2, 5 changed files, 51 bottom-level topics re-briefed (the
  lookup judge bug), 8 changed parent, rewriting both parents' briefs and
  above (`docs/evaluations/2026-11-weberp/syncs/t2-2d8fa77-job.txt`);
  streamlink 0 in 18 syncs, webERP t3 0.
- Want: a topic's clustering vector is `[√0.6·brief text ; √0.4·folders]`,
  the folders taken from the paths of the sections under it, in both the
  build (`cluster-briefs`) and repair (`migrate_children`,
  `replace_children`, attach). Parent centroids are the mean of these.
- Which folders (user, 2026-11-13): the mean of the `folder_vector`s of
  every section under the topic, renormalised; not their common root. A
  topic over `webERP/includes/session.php` and `webERP/api/api_login.php`
  keeps `includes/` and `api/` at half weight each, where a common root
  would give only `webERP/`.
- Check: a re-brief with unchanged sections moves no topic (test); the
  webERP t2 snapshot (`~/hrono-weberp/db/snap-842d073.db` synced to
  2d8fa77) moves fewer than 8; docs/clustering.md says the new rule.

(po 2026-11-13: folded into E071 tickets 2-4)
