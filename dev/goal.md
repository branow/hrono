# Goal contract

Written by the PO from the user's goal; checked by qa on every epic and by
the acceptance agent before the run is done. Builders never edit it.

Run goal: go through backlog and start fixing app

## Purpose
An admin or curator whose tree follows a changing codebase gets a sync that
rewrites only what really changed, costs what the estimate said, keeps the
tree where it was, and ends cleanly; and can remove, rename and tell apart
trees and sources without hand-editing the database. The scope is every open
file in `dev/backlog/` on 2026-11-13 (D21): most come from the evaluations
in `docs/evaluations/` (webERP, streamlink incremental, heterogeneous),
four carry the user's own rulings of 2026-11-13.

## Outcomes
Pass/fail, on the real app: copies of stored trees (the flask bench, the
webERP snapshots in `~/hrono-weberp/db/`, the streamlink step snapshots in
`~/hrono-incremental/db/step-NN.db`), never the originals, through the CLI
and the dashboard as installed. Text models point at the fake provider
unless a line names real calls (D22). Every outcome is `asked`: it traces to
a backlog file the user wrote or kept.

- O1 (asked) A sync rewrites every brief whose topic changed and no other.
  A leaf with changed members is always judged or re-briefed
  (`sync-changed-leaf-escapes-judge`); an upper brief goes stale only when
  a relation's file content changes, never because model-written
  `brief_uses` text or an outside leaf's opening line was rewritten
  (`upper-signature-hashes-model-text`); a talk-back brief is retried once
  per change, then settled and still listed on Health
  (`talk-back-brief-rewritten-every-sync`).
  Evidence: streamlink step-06 copy synced to step 7's commit, the leaf
  holding `src/streamlink_cli/main.py` judged or re-briefed and its
  `member_signature` moved; the webERP `snap-842d073` copy synced to
  `2d8fa77`, brief-upper calls only over changed relations, counted against
  today's main on the same copy; three no-change syncs on a streamlink copy
  make zero calls.
- O2 (asked) The judge decides on the change itself. It gets the before
  and after of a looked-up file (or of the sections the statement came
  from) and can answer `none` (`lookup-judge-sees-whole-file`); it can
  answer `mechanical` (format, lint, typing: what the brief states is
  unchanged), which rewrites nothing and is logged as its own word
  (`mechanical-change-verdict`, built after the two above, then measured);
  `minor` marks the leaf and its parent stale, no higher, `major` climbs as
  today (`minor-verdict-stops-at-parent`); judge calls run on the pool the
  brief stage uses and the token cap reaches every provider that takes one
  (`judge-runs-serial`).
  Evidence: real judge calls (D22) on webERP t2's looked-up topics: fewer
  than the 51 of 51 material of `docs/evaluations/2026-11-weberp`; streamlink
  steps 6 and 16 replayed on copies of steps 5 and 15, cost and verdicts
  recorded against 51.4% and 56.6% of a build today; step 1 replayed
  rewrites the leaf and its parent only (2 + 2 today); judge output tokens
  per verdict measured before and after; wall time of a 20-verdict judge
  stage before and after.
- O3 (asked) A sync keeps the tree where it was. The section part of repair
  (split, migrate, dissolve) runs right after update and before propagate,
  so each topic is briefed once per sync; the topic part stays after the
  briefs (`repair-before-brief`). A topic clusters and moves on
  `[sqrt(0.6) brief text ; sqrt(0.4) folders]`, folders the renormalised
  mean of its sections' `folder_vector`s, in the build and in repair
  (`topics-placed-by-path-too`).
  Evidence: a test where a sync splits a topic and each new topic's brief
  is written once (call count); a re-brief with unchanged sections moves no
  topic (test); the webERP `snap-842d073` copy synced to `2d8fa77` changes
  fewer parents than today's main on the same copy with the same models; a
  tree built before the change gets no topic moves from the new rule alone
  on its first sync; docs/architecture.md and docs/clustering.md say the
  rules.
- O4 (asked) A build costs less and every estimate tells the truth. A
  lookup brief is asked again only when it made no lookup or a line says a
  connection was never searched; "not read", "not opened", "not pursued"
  are accepted (`lookup-second-ask-only-when-unsearched`, the user's option
  C). Build, sync and upgrade estimates count lookup turns, second asks,
  the judge, insights, repair re-briefs and migrations, priced from the
  tree's own ledger when it has one (`estimate-misses-lookups-and-insights`,
  E064 followups). A job reclaimed after a restart reports the whole job's
  work (`reclaimed-job-result-counts-last-run`). Home's rewrite plan is one
  query, not one per condensation (E064 followups).
  Evidence: on `snap-842d073`, offline, the number of the 132 briefs the new
  rule would send back (about 120 today); estimates computed on the webERP
  snapshots set beside the real $60.28 build and $80.55 threads sync, within
  the range they print; a flask-copy sync killed mid-run and reclaimed whose
  result counts equal its ledger rows; Home load time on the largest stored
  tree before and after (0.55 s today on bcreg).
- O5 (asked) Model calls end cleanly (`claude-code-stop-and-timeout`).
  Stopping `hrono serve` ends its `claude -p` subprocesses; a claude-code
  timeout leaves the item for the next run instead of failing the job; a
  reply cut at the output limit is detected from its stop reason and never
  stored as whole; the openai default output limit fits a brief.
  Evidence: on the flask copy with one real claude-code call in flight
  (D22), stop the server: no `claude` child of it left after 25 s (D27); a test
  provider that times out on one item leaves it pending while the job
  finishes the rest; a truncated reply is refused (test per provider).
- O6 (asked) An admin removes, renames and tells apart trees and sources.
  `rm` of a tree removes its topics, briefs and history, says what went,
  and never reports the tree as "maps every source"; `rm` of a source
  either drops its sections from every tree or is refused naming the trees
  that read it; both say what will be deleted before the yes
  (`rm-leaves-data`). `hrono tree config rename <old> <new>`, its API route
  and the dashboard rename a tree in one transaction, history included,
  refuse a taken name or a running job, and name what outside the server
  still says the old name (`tree-rename`). The Sources page shows the trees
  that read each source, filters to one tree with a way to see all, and
  marks two sources over the same location (`E067`).
  Evidence: on the flask copy with a second tree `smoke` over a second
  source: the CLI transcripts, row counts per table before and after, and
  screenshots of Sources and the rename form at 390 and 1440, light and
  dark.
- O7 (asked) The small qa followups are fixed, each folded into the epic
  that touches its area: a finding with an odd number of backticks renders
  every pair as code; a failed review in uk names its item in Ukrainian
  once; a run's Spent card shows cents; a settle that did nothing says so
  (E066, D28); `POST /jobs` refuses any
  tree-scoped op on an unregistered tree (E065); the moving line is short
  in en and uk, and the raw-baseline test fails without its fix (E064); an
  unscoped embed skips condensations of other models (E061); the copy
  check works on text written without spaces, and a copy stored before the
  rule shows on Health (E055).
  Evidence: a test per item that fails without its fix; the uk and en
  pages at 390 for the copy items.

## Quality bars
- A sync with no source change makes zero model calls.
- A one-section change: the leaf and at most its parent rewritten on a
  `minor` verdict.
- Fast suite under its 90 s budget; full suite green.
- Touched dashboard pages: no horizontal scroll at 390, keyboard reachable,
  light and dark, en and uk copy from GLOSSARY.md.
- A stored tree upgraded to this run's code is never rebuilt and its first
  sync's cost is announced (the E064 notice) when a rule change rewrites
  briefs.

## Non-goals
- The bcreg rebuild and E054 501-505 checks (`bcreg-rebuild-checks.md`,
  Q3): on the user's go only.
- Teaching autodev's `ui-check` to skip closed disclosures (E065 followups):
  a fix to the plugin, not to hrono.
- New features beyond the backlog; recall quality.

## Assumptions
Each is a decision in decisions.md.
- The scope is every open backlog file of 2026-11-13 except the two
  non-goals above (D21).
- Real model calls per epic: at most 10 brief, review or upper calls and
  150 judge calls, on copies of stored trees, never a rebuild (D22, Q4).
- Order: what makes a sync correct (O1) first, then the judge (O2), then
  tree stability (O3), cost and estimates (O4), clean ends (O5), admin
  management (O6); O7 items ride with their area (D23).

## Human checks
- Full re-runs of the evaluations with real models (webERP t2 and the
  threads source, the 18 streamlink steps) to confirm the savings at scale.
- The bcreg rebuild and the `tree-L3` agent runs (Q3).
- One sync on a metered Anthropic key, to confirm the estimate's price.
