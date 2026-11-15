# Decisions

What the PO decided for you, why, and how to undo it. Newest last.

- D1 2026-11-02: "minor fixes" in the run goal means E054's small tickets:
  506 (update condenses before placing), 511 (upper briefs abstract), 512
  (copy check) and 521 (Conventions part). Why: they sit in the epic you
  merged with insights on 2026-11-02 to share one prompt batch, and each is
  small and checkable without a rebuild. Replaces: nothing (the goal named
  no fixes). Undo: answer Q1 b or c.
- D2 2026-11-02: qa verifies with real model calls, at most 10 per epic,
  on the claude-code subscription, on the flask bench copy and the stored
  xgboost/bcreg trees; never a rebuild. Why: a pass checked only on a fake
  model is not a check, and your pilot rule caps a first run at 10 calls.
  Undo: answer Q2 b.
- D3 2026-11-02: the seeded insights prompts are written from the generic
  recipe of your private experiment (`~/hrono-private/insights`), with no
  name, code or data of that corpus in the repository. Why: that recipe
  measured $2.43 per pass and 8-11 true findings; private evals stay out of
  git. Undo: replace the seeded prompts in the registry.
- D4 2026-11-02: E054 501-505 (grouping, code in since 56c718e, 1086985)
  are not verified in this run. Why: their check needs the bcreg rebuild,
  which runs only on your go. Undo: answer Q3 b.
- D5 2026-11-02: E054 is split into six epics of at most three tickets:
  E055 (511, 512, 521), E056 (506), E057 (531 and the counter), E058 (the
  pass: 532-534), E059 (535, sync) and E060 (536, dashboard); E054 is in
  `archive/`, 501-505 in `backlog/bcreg-rebuild-checks.md`. Why: an epic
  of 18 tickets costs far more per line to build and verify. Undo: none
  needed; the tickets are the same.
- D6 2026-11-02: the per-topic count of unreviewed brief characters is
  derived from stored briefs and pass records, not kept as a stored number.
  Why: a stored counter drifts on hand edits, reverts and undo. Undo:
  amend E057 ticket 2.
- D7 2026-11-02: the dashboard shows insights on the topic page (chip,
  findings card, the existing versions diff), in tree settings and on
  Usage; no Insights page or tab. Why: the goal keeps findings inside the
  brief, and the topic page is where a curator checks a brief. Undo: a new
  epic for a page.
- D8 2026-11-02: "the root always gets a pass" means on a build, or when
  anything under the root is unreviewed; a settle or sync with nothing new
  under the root reviews nothing. Why: a re-pass on an unchanged tree costs
  about $2.50 and finds nothing new. Replaces: the root on every run (E057's
  dry run). Undo: drop the line from E058 ticket 3.
- D9 2026-11-02: the export's root page keeps its opening plus the parts
  the root's insights extension wrote (its findings), not the opening alone.
  Why: an agent reads `root.md` first and the root pass's findings are the
  tree-wide rules the step exists for; today they reach only recall and the
  node page. Replaces: `_routing` keeping only the opening for every root.
  Undo: drop E059 ticket 3. The page's size is measured and logged.
- D10 2026-11-02: the export's extended root page may be up to 5 times the
  unextended one (flask: 4834 vs 1111 bytes, 4.35x), and it keeps every
  line the root pass wrote; no cap on the findings. Why: the findings are
  the tree-wide rules an agent reads root.md for, and 4.8 KB is far below
  the 24 KB root that once made the export cost more than the repository;
  capping would drop findings D9 keeps. Replaces: E059's 2.5x bound.
  Undo: amend E059 ticket 3 with a cap (Conventions and Hazards only, or a
  character budget).
- D11 2026-11-02: with two text models and no `condense` role, a sync
  fails with the build's message instead of placing by the raw vector.
  Why: a sync that silently places on another vector space than the build
  breaks O6, and a paid stage must tell "not configured" from "ambiguous"
  (lessons). Replaces: the sync's "no condense model: placed by the raw
  vector" outcome in that setup. Undo: drop E061 ticket 1's third line.
- D12 2026-11-02: `settle` with insights on runs the due reviews (the
  topics the dry run names, root last) even when churn does not trip, and
  re-briefs only their parents; tree settings get "Review now", which queues
  it, and the estimate line says what runs the reviews. Why: acceptance 1
  found no action that runs the reviews the estimate names (O2 says settle
  does). Replaces: settle doing nothing below its churn trigger. Undo: drop
  E062 ticket 1; a full `maintain` remains the only path.
- D13 2026-11-02: the one-time rewrite after an upgrade (briefs of an
  older default prompt, members moving to condensation vectors) is
  announced on Home and Health with its estimated calls, not suppressed;
  a second unchanged sync must cost nothing. Why: the new prompts and the
  single vector space are what this run delivered (O5, O6); the fault was
  paying 62 calls unwarned. Replaces: nothing. Undo: amend E064 ticket 1.
- D14 2026-11-02: acceptance 1's gaps are fixed in this run as E062-E064
  (about 2.7 h and 450k tokens, then a second acceptance), not proposals: gaps 1-3, 5 and 6 sit in
  O2, O4, O5 and O6, and gaps 4 (source url ignored) and 7 (a flaky test)
  are defects a user hits. Undo: archive E064 ticket 3.
- D15 2026-11-02: E062's followups are fixed in this run, not left for
  later: a `hrono tree review <tree>` CLI command (the README pointed a CLI
  admin at `POST /jobs`, documented as debugging only), the README cost
  ($2.80 a topic, as the dry run says), the Runs message after Review now,
  the two-source evidence version, and the nav overlaps at 390, all in E063;
  the manual-split flake in E064. Why: each is a gap a new user hits on O2
  or the 390 bar. Replaces: nothing. Undo: drop E063 ticket 3.
- D16 2026-11-03: E064 goes back for one round instead of merging with
  followups: a tree synced before the upgrade keeps its raw-vector monitor
  baseline, so its second unchanged sync can still settle and pay calls,
  the very fault E064 fixes. The round also fixes the boot torch race in
  the app (a sync right after `hrono serve` fails "the reduction failed")
  rather than in the test, and steadies the live-run browser flake.
  Why: the bench copy had no baseline, so qa could not see it; most real
  upgraded trees have one. Replaces: merging at 317990a. Undo: accept
  317990a and leave the items in backlog/E064-followups.md.
- D17 2026-11-03: E063 accepted at eb7e939; its followups become E065
  instead of waiting for acceptance 2: a review that fails from Review now
  or `hrono tree review` never shows on its topic (O4 holds only for a
  sync), the failed card also says "found nothing to add", the uk chip shows
  English level words, the low chip looks like plain text, E063's hidden
  closed disclosures break find-in-page; plus `POST /jobs` settle on an
  unknown tree and an unbounded threshold. Why: the first is a gap on an
  asked outcome a curator hits on a provider outage. Replaces: leaving them
  in backlog. Undo: archive E065, items back to backlog/E063-followups.md.
- D18 2026-11-03: E065 accepted at d347ea1; its four small followups
  (the CLI failure line naming the topic, the Review now run title,
  POST /jobs other ops on an unknown tree, ui-check reading undrawn closed
  disclosures) wait for acceptance 2 instead of a new epic. Why: none stops
  O2 or O4, an epic of polish alone costs about 120k of the 376k left, and
  acceptance 2 needs 150k. Replaces: nothing. Undo: author an epic from
  backlog/E065-followups.md.
- D19 2026-11-03: acceptance 2 passed O1-O6 with six small gaps; they are
  one epic, E066 (findings chip and code, the settings line after reviews,
  the review run title, the upgrade estimate with cache writes and to
  cents, two fast-suite flakes), with the CLI failure line naming the topic
  from E065's followups, then a scoped acceptance 3. Why: each is a gap a
  curator sees on O4 or a contributor's red gate; the estimate off by 2x
  misleads an admin deciding to upgrade. Budget: about 120k + 150k of the
  320k left. Replaces: ending the run on acceptance 2. Undo: archive E066,
  items back to backlog.
- D20 2026-11-03: E066 accepted; its four qa followups (odd backtick count
  shows raw, uk failure line keeps English item, run Spent card to four
  decimals, an idle settle titled as placing) wait for acceptance 3 instead
  of a new epic. Why: none stops an outcome, and an epic (~120k) plus
  acceptance 3 (~150k) exceeds the 232k left. Replaces: nothing. Undo:
  author an epic from backlog/E066-followups.md.
- D21 2026-11-13: the run goal "go through backlog and start fixing app"
  means every open file in dev/backlog/ on 2026-11-13, framed as outcomes
  O1-O7 of goal.md, except the bcreg rebuild (waits on Q3) and the ui-check
  item of E065-followups (a fix to the autodev plugin, not hrono). Why: the
  user wrote or kept each of them that day, four with rulings. Replaces:
  the insights run's goal. Undo: name the files to leave out; their
  outcome lines go.
- D22 2026-11-13: qa may spend, per epic, at most 10 real brief, review or
  upper calls and 150 real judge calls (one-word verdicts on the judge
  model), on copies of stored trees (flask bench, ~/hrono-weberp,
  ~/hrono-incremental), never a rebuild. Why: the judge and sync fixes can
  only be shown with a real judge; 150 haiku verdicts cost far less than
  one webERP sync. Replaces: D2's 10 calls. Undo: answer Q4 b.
- D23 2026-11-13: order: sync correctness (O1), the judge (O2, mechanical
  last, then measured, as the user ruled), tree stability (O3), cost and
  estimates (O4), clean ends of model calls (O5), tree and source
  management (O6); small followups (O7) fold into the epic of their area.
  Why: O2-O4 are measured on syncs O1 makes correct; a wrong rewrite count
  would void their numbers. Undo: reorder plan.md.
- D24 2026-11-13: the backlog run is eight epics: E068 sync rewrites what
  changed (O1, with the E061 embed and E055 copy followups), E069 the judge
  sees the change and minor stops at the parent (O2), E070 mechanical (O2,
  after E069, measured), E071 repair before briefs and topics placed by
  folders (O3), E072 second ask and estimates (O4), E073 Runs and Home
  report the whole job (O4, with the E064 and E066 copy followups), E074
  clean ends of model calls (O5), E067 remove, rename, Sources shows trees
  (O6, with POST /jobs from E065). E067 keeps the id the user gave the
  Sources item and runs last (priority medium). The judge token cap goes in
  E069 (O2 measures it); stop, timeout and truncation in E074. Why: one
  area per epic, 3-5 tickets, the order of D23. Undo: re-plan plan.md.
- D25 2026-11-13: `rm` of a source is refused while a scoped tree names it
  (the trees named); otherwise it deletes the source's sections, passages
  and embeddings, and unscoped trees repair the topics that held them on
  their next sync. Why: deleting a source a tree was configured to read
  would leave that tree's config pointing at nothing; unscoped trees map
  every source by definition. Replaces: rm-leaves-data's "either/or".
  Undo: make rm drop the source from scoped trees' configs too.
- D26 2026-11-13: a tree rename changes only the server's database; it
  names, but does not edit, `~/.hrono/agent.json` and export folders. Why:
  those are the user's files, outside the server. Undo: add a flag that
  rewrites them.
- D27 2026-11-13: O5's "no claude child left after 5 s" becomes 25 s. Why:
  the SDK's close waits 5 s, SIGTERMs, waits 5 s, then SIGKILLs (research/
  claude-agent-sdk-lifecycle.md); killing earlier loses the session flush.
  Undo: kill pids ourselves after 5 s.
- D28 2026-11-13: the run Spent card at four decimals (E066 followups) is
  part of O7, in E073. The E065 ui-check overlap items are archived: they
  are fixes to autodev's ui-check, not hrono (D21). Undo: file them again.
- D29 2026-11-13: claude-code `effort="low"` applies to every call without
  lookups (judge and condense), as E069 shipped it. Why: the module's
  settled rule is thinking off for condensation (1k-7k thinking tokens a
  call measured), and `thinking` disabled alone did not stop it. E072 t4
  compares three condensations at both efforts. Undo: pass low effort
  only for the judge through `_capped` params.
- D30 2026-11-13: E069's followups go to the epics in their area, not
  back to E069: the judge's hunk window to E070 (t5), the reasoning-model
  cap and `_cap_field` to E074 (t3); the quiet webERP sync (E071 dev's
  finding) to E072 (t5). Why: one more round on E069 costs a qa pass;
  E070 rewrites the same judge input next. Undo: move the tickets.
- D31 2026-11-13 (E071 T3): on a stored tree's first sync under the
  brief-and-folders rule (`topic_space` 0 to 1), edges stored as attached
  by proximity are recorded unforced in place, not reviewed. Why: the old
  rule placed them, and O3 says no topic moves from the new rule alone;
  qa measured 2 such moves and 5 calls on webERP. Edges attached after
  the switch keep the settled always-reviewed rule, so this is neither
  dropping attached review (qa's option i, your design choice) nor
  accepting one rearrangement (option ii). The 3 files that re-diff on
  every webERP sync stay in E072 t5 (D30). Replaces: T3's literal Done
  when, which those 3 files made unmeasurable. Undo: drop the unforce
  step; the first sync then reviews those edges once.
- D32 2026-11-13 (E070 finding): a leaf the judge settles as `none` keeps
  its brief and adopts its new member set, as `mechanical` does; `minor`
  and `major` re-brief the leaf. Why: your ruling on `mechanical` says it
  "rewrites nothing, like `none`", and the judge's `none` already means
  nothing the brief states becomes wrong, incomplete or worth updating;
  today a `none` leaf is re-briefed anyway (42 leaf calls for 42 `none`
  topics on the step 6 replay). Built in E072 t6. Replaces: the brief
  stage re-briefing every leaf whose member signature moved. Undo: drop
  the adopt step for `none`.
- D33 2026-11-13 (E074 review): E074 goes back one round instead of
  merging with a followup epic: O5 says a claude-code timeout leaves the
  item for the next run, and brief and upper, which make most calls, still
  fail the whole job. The round also takes qa's five small O5 followups
  (stop path RuntimeError, stop logged as failure, cut message, CLI
  outcome lines, openai reasoning-model probe). Replaces: accept with
  `E074-followups.md` in the backlog. Undo: accept 18257fc and author the
  followups as an epic.
- D34 2026-11-14 (E070 T3): T3 records what was measured instead of four
  real-judge replays: step 6 with the real judge (qa's 96 calls) and step
  16 as a dry run, no gate-off replays, no judge calls past D22's 150, and
  the 6 + 2 gate verdicts for your hand check instead of ten. Why: steps 6
  and 16 hold real changes next to the lint bump; the gate clears 6 of 48
  and 2 of 38 topics, the judge said `mechanical` 0 times, so ten
  mechanical verdicts do not exist and more replays would only confirm
  it. The saving left is D32's `none` adopt (E072 t6). E070 also gains t6:
  qa's three false `mechanical` cases (class-body field types and
  dataclass fields, a typing import still used) and the claude-haiku-5-5
  price row. Replaces: T3's "cost a small part" and its four replays.
  Undo: raise D22's judge cap and run the remaining three replays.
- D35 2026-11-14 (E074 review): E074 merges at 8554b4a; qa's four round-2
  followups ride with the epics in their area instead of a third round:
  adopt briefing again a topic the brief stage left (a second 300 s
  timeout per sync, its `topics_left` lost) and a one-topic hang stub go to
  E072 t6 (the adopt step); a sync's outcome summing its stages' left
  counts and the uk `stale`/`measured` words go to E073 t1 and t4. Why:
  O5 holds (the job ends, the item stays, the CLI and run page say so);
  what is left costs time and wording, not a lost item. Replaces: another
  round on E074. Undo: author the four as their own epic.
- D36 2026-11-14 (E070 review): E070 merges at 702de1a; qa's two round-2
  followups ride with the next epics instead of a third round: the gate
  passing a removed `TYPE_CHECKING` import while its block stays goes to
  E072 t6 (the verdicts that rewrite nothing), the run page scrolling
  sideways at 390 px (predates E070) to E073 t4. Why: O2 holds on the
  measured steps (6 and 2 true mechanical verdicts, the three false yeses
  judged); a `TYPE_CHECKING` import removal is rare in a lint commit and
  costs one kept brief, not a lost change. Replaces: another round on
  E070. Undo: send E070 back with the gate line.
- D37 2026-11-14 (E072 review): E072 merges at 69910f2; qa's round-1
  and round-2 followups ride with E073 as t6 instead of a third round:
  a quiet sync's estimate says 0 calls (not "about 60"), `sections=0`
  prices no leaf, the CLI names `--sections N`, a metered lookups basis
  says what it leaves out, the gate keeps `Optional`/`Final` annotation
  names used, and three copy and docs fixes. The prune basis flip (a tree
  column on `llm_calls`, a schema change) and repair's re-measure cost
  stay in backlog. Why: O4's Done whens hold on real ledgers (webERP,
  threads, streamlink step 18) and the range contains every real cost;
  what is left is a misleading midpoint and rare gate cases, not a wrong
  range. Replaces: another round on E072. Undo: send E072 back with t6.
- D38 2026-11-14 (acceptance pass 1): its five gaps become two epics
  after E073, instead of reopening E073 in flight: E075 (the streamlink
  replay harness and its README figures, an upgrade's owed section moves
  announced on Home and Health) and E076 (rename CLI words and leftovers
  path, Sources at 390, the SyntaxWarning, and E073's qa round-1
  followups: estimate `--sections -1`, `<$0.01`, no fixed 40 s, the
  restart hint, dark faint contrast). Both wait on E073 for shared files
  (`health/upgrade.py`, the settings and run templates, the CLI
  estimate). Why: each gap is a defect in an asked outcome or quality
  bar; E073 is in flight and may not be edited. Cost: about 3.1 h and
  470k, inside the budget. Undo: archive E075/E076, restore the backlog
  files from `archive/acceptance-1-*`.
- D39 2026-11-14 (E075): a stored tree's owed section moves are
  announced, not suppressed: the upgrade notice and Health count the
  sections repair would migrate, decided without a model call, and price
  the judge, brief, upper and insights calls they cause. Why: the moves
  are real misfits the tree carries from older code (webERP README, "A
  repeat sync"); skipping them on quiet syncs would leave them forever,
  while the quality bar asks that an upgrade's first-sync cost be
  announced. If dev finds the moves come from the E071 placement rule
  alone, that breaks O3 and is fixed instead. Replaces: a notice that
  counts only older briefs and condensation moves. Undo: drop the owed
  moves from `health/upgrade.py`.
- D40 2026-11-14 (acceptance pass 1): D34's basis was wrong. The replays
  behind it synced steps 5 and 15 to step 18's commit (the harness's
  `GIT_CONFIG_GLOBAL` redirect is dropped by hrono's git env allowlist);
  on the right commit the gate clears 25 of 32 topics on step 6, 14
  judge calls, 4 + 4 briefs. The product built under D34 stands (more
  replays were not needed); only the README figures and the hand-check
  list change, in E075 t2. Undo: none needed.
- D41 2026-11-14 (E073 review): accepted at be4d7a9; its qa round-2
  followups become E076 t5 (a reclaimed run's brief-upper and monitor stage
  lines count what was written once, not ledger rows or both runs; "Topics
  touched 26 of 24"; one `_plain` helper), and uk Home's "Needs attention"
  items, English today, join E076 t4. Why: the run's headline counts are
  right, so the outcome holds; the stage lines are a defect in O4's
  evidence a curator reads, cheap to fix beside E076's run page hint.
  Cost: about +0.35 h, +60k, inside the plan. Undo: drop t5 and the t4
  line from E076, restore `backlog/E073-followups.md` from `archive/`.
- D42 2026-11-14 (E075 review): accepted at cef92a3. Its qa followups,
  E076 qa r1's four small gaps and the flaky manual-split test become
  E077 (after E076): Home's owed-moves answer stored per tree state and
  filled off the request path (first Home view was 5.9 s on webERP, 12.6 s
  on threads, after every restart), insights counted and owed moves shown
  beside older briefs, Sources' whole path and uk Spent note at 390, a
  judged-and-kept brief not counted as written, the flake fixed. Why: O4
  asks that Home loads fast and the estimate tells the truth; a 6-13 s Home
  on the upgrade it announces breaks both. Cost: about 1.6 h, 190k, inside
  the plan and the 609k tokens left with acceptance. Undo: archive E077,
  restore the three backlog files from `archive/`.
- D43 2026-11-14 (E077 review): accepted at aff15a8. Its three qa minors
  (install-wide state hash recomputes after another tree's run, the
  checking card reloads the page every 3 s, stale checking shots) stay in
  `backlog/E077-followups.md`: none blocks a user and no epic is left in
  their area. The plan's last step is acceptance, which also checks one
  flask copy's owed-moves notice against a replayed sync. Undo: author an
  epic from that backlog file.
- D44 2026-11-14 (E077 merged at 44c80f6): every epic of the plan is
  merged and O1-O7 hold as far as the merged epics show; the PO returns
  `satisfied` and the run goes to acceptance as a new user. The backlog
  minors (`E072-followups.md`, `E077-followups.md`) stay for a later run;
  `bcreg-rebuild-checks.md` stays a non-goal (Q3). Undo: author an epic
  from either followups file.
- D45 2026-11-14 (acceptance pass 2): its two gaps become E078, one epic
  of two tickets after E077. Home's moving line says "N sections are placed
  again by their condensation" instead of "move to their condensation's
  topic" (287 said, 64 moved on the flask copy), and a price whose low end
  is under a cent reads "up to $X" (webERP's "about <$0.01–$19.07"); a sync
  estimate of 0 sections is $0.00 at both ends. Why: O4 says every estimate
  tells the truth. Rejected: measuring the moves on a copy before the sync
  (it embeds every condensation; too costly for one line, and the count it
  replaces is not wrong, only its words). Cost: about 0.75 h and 110k,
  plus a scoped acceptance recheck of about 0.5 h and 100k, inside the
  312k left. Undo: archive E078, restore the two
  `archive/acceptance-2-*.md` files to `backlog/`.
- D46 2026-11-14 (E078 qa r1 ruling): Home's moving line keeps the decided
  text of D45 and may wrap to two lines inside its list item at 390 (en
  337 px, uk 404 px in a 290 px item at the 14px body). Done when 1 now asks
  for one line at 1280 and one unclipped list item at 390. Why: a shorter
  line loses the meaning in uk, a smaller font breaks the design system,
  and the old text wrapped too; ui-check finds 0 problems. Replaces: "one
  line at 390 and 1280" in E078. Undo: an epic with a shorter en and uk text.
- D47 2026-11-14 (acceptance pass 3): its one gap, the fast suite hanging
  near its end in 1 run of 6 with no traceback, becomes E079 (infra, two
  tickets): pytest-timeout with a 60 s per-test bound and the thread
  method, then 30 clean-clone runs to name and fix the waiting test. Why:
  the quality bar says the fast suite stays under 90 s, and every later
  gate stalls on a hang. Rejected: only `faulthandler_timeout` (the run
  still waits forever); raising the bound. The E078 copy minors stay in
  backlog (not gaps, another area). It is an epic the approved plan did
  not have, so plan.md waits on a new `go`. Cost: about 1.15 h and 150k,
  plus the recheck (0.5 h, 100k). Undo: archive E079, restore
  `archive/acceptance-3-suite-hangs-near-end.md` to `backlog/`.
- D48 2026-11-15 (E079 review, acceptance 2026-11-15 pass 1): E079
  accepted with `timeout_method = "signal"`, not the "thread" it named
  (under xdist thread crashes the worker 9 times and shows no stack). The
  pass's one gap (a traceback per "still loading" recall in the serve
  terminal) becomes E080 with E079's faulthandler followup and the E078
  estimate-copy followups (1 section, 0 sections, the sections bound, uk
  "до" repeated). Why: a defect a user hits on first run, inside the
  approved run; the followups share its small size. Cost: about 0.9 h and
  130k, inside the 464k left. Undo: archive E080, restore
  `archive/acceptance-1-serve-traceback-while-model-loads.md`,
  `archive/E078-followups.md` and `archive/E079-followups.md`.
- D49 2026-11-15 (acceptance 2026-11-15 pass 2): its one gap, the suite
  hanging in 2 of 8 runs inside SQLite's C code (a test writes on the
  connection it injected into `create_app` while the app's worker polls
  it), becomes E081 (infra, three tickets): reproduce on demand, move
  test writes onto a second connection to the same file with a guard,
  and a per-test `faulthandler` exit backstop. Why: E079's goal (the
  suite ends every run) is not met, so this is the same planned bar, not
  a proposal. Rejected: a higher bound, reruns, product changes for
  tests. Cost: about 1.5 h and 150k, plus the recheck (0.5 h, 100k),
  inside the 390k left. Undo: archive E081, restore
  `archive/acceptance-2-2026-11-15-suite-hangs-on-shared-connection.md`
  to `backlog/`.
