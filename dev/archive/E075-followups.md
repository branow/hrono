# E075 followups (qa round 1)

- Home's first view of a stored tree that was never synced runs the dry section pass: 5.9 s on webERP snap-842d073, 12.6 s on the threads copy, again after every server restart (the cache is in memory); `src/hrono/health/upgrade.py:115` `_owed`; keep the answer in the database per tree state, or decide it off the request path.
- The owed-moves plan counts judge, brief and upper calls but not insights (the webERP first sync made 5), and `plan` asks for owed moves only when no brief is older and no section is moving, so a tree with both misses the moves; `src/hrono/health/upgrade.py:109`, `:277`; add insights and add the owed topics to the older/moving plan.
- An owed-moves-only notice keeps "See which briefs", which lands on Health's "Briefs to rewrite: Every topic has a brief that holds"; `src/hrono/server/templates/overview.html:40`; hide the link (or point it at the moves) when `rewrite.owed` and nothing else.
- The webERP README quotes "$0.01 to $15.97" where the page says "<$0.01–$15.97"; `docs/evaluations/2026-11-weberp/README.md:931`; copy the page's figure.
