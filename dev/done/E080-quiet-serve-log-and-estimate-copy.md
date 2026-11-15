---
id: E080
title: the serve log stays quiet while the model loads, and the estimate says what it means
priority: high
kinds: [backend]
depends_on: []
outcomes: [O4, O7]
journeys: []
waits_on: []
---

## Goal
An admin watching the `hrono serve` terminal sees a fault only when there
is one. Today each recall made while the embedding model loads prints a
40-line traceback (4 on a first flask use, acceptance 2026-11-15 pass 1),
which reads as a crash and buries real errors. The same admin reading
`hrono tree estimate` gets "1 sections", "about 0 model calls ... roughly
0 s" for `--sections 0`, and a 20-digit `sections` is priced instead of
refused; the uk upgrade line repeats "до". Doing nothing: the first-run
log looks broken and O4's "every estimate tells the truth" reads wrong on
its edges.

## Build on
- `src/hrono/server/errors.py` `_handle_app_error`: keep its one layer;
  an expected state (`Unavailable`, 503) logs one warning line, like the
  4xx branch. No new logging setup.
- The plural pattern already in `src/hrono/tree/commands.py:310`
  (`word = "section" if ... == 1 else "sections"`).
- The route's existing pydantic/Query validation for the sections bound
  (an `Invalid` in the app envelope, as other bad parameters).
- pytest's own `faulthandler_timeout` ini option, beside E079's `timeout`.

## Tickets

### 1 a "still loading" recall logs one line, a real fault still logs its traceback
Change: in `_handle_app_error`, an `Unavailable` (or any AppError marked
as an expected wait) logs one warning line with its code and message, no
`exc_info`; other 5xx keep the traceback.
Done when:
- [ ] on a flask bench copy right after `hrono serve` starts, 4 `hrono
      recall flask "how does flask route a request to a view"` calls while
      the model loads print at most one line each in the serve terminal
      beside the access log, and no `Traceback`; the CLI still says "the
      embedding model is still loading"
- [ ] an unexpected exception in a route (test) still logs its traceback
      and returns the generic `internal-error` body

### 2 the estimate CLI and route say what they mean at 0, 1 and absurd sizes
Change: "1 section" in the estimate line; `--sections 0` says "no model
call" instead of "about 0 model calls ... roughly 0 s"; the estimate route
refuses `sections` above a sane bound (say 1,000,000) with an `invalid`
envelope; the uk metered "up to" line no longer repeats "до"
(`locales/uk/upgrade.json:13`, its own sentence key if needed).
Done when:
- [ ] on the flask copy, `hrono tree estimate flask --sections 1` reads
      "1 section", `--sections 0` reads "no model call" and $0.00, and
      `GET /trees/flask/estimate?sections=99999999999999999999` is a 4xx
      `invalid` naming the bound
- [ ] the uk Home upgrade notice with a sub-cent low end reads once
      "не більше" (or the chosen wording), not "до сплати до", at 390

### 3 a hang inside native code still dumps its stacks; docs wrapped
Change: `faulthandler_timeout = 90` beside `timeout` in `pyproject.toml`,
named in CONTRIBUTING.md with the 60 s bound; reflow
`docs/dashboard.md:71` at 80.
Done when:
- [ ] the fast suite is green and under 90 s with both options
- [ ] `docs/dashboard.md` has no line over 80 characters added by E078

## Out of scope
- The install-wide rewrite-plan hash and the checking card reload
  (`backlog/E077-followups.md`): another area.

## Tried

## Log
- 2026-11-15 po: created from acceptance 2026-11-15 pass 1's gap and the
  E078/E079 followups (D48).
- 2026-11-15 dev r1: t1 bc989d5: fresh serve on flask copy, 4 recalls: one warning line each, 0 Traceback, CLI still says model loading; mutation: drop the Unavailable exemption -> test_errors fails.
- 2026-11-15 dev r1: t2 deafd47: real serve: estimate --sections 0 "no model call" $0.00, --sections 1 "1 section" (also in basis), sections=99999999999999999999 -> 422 validation-error "<= 1000000"; uk "up to" -> "не більше" (test_ui_upgrade, 390 shot not taken); mutations: drop Query(le), revert uk word, drop calls==0 branch, drop singular -> each fails a test.
- 2026-11-15 dev r1: t3: faulthandler_timeout=90, CONTRIBUTING line, dashboard.md:71 wrapped; fast suite 2503 passed in 47 s. Head 564aa27.
- 2026-11-15 qa r1: pass at 9953c58. Drove on a fresh flask bench copy: 4 recalls while the model loaded, each one warning line beside the access log, no Traceback, CLI said still loading, 5th answered 200; `tree estimate flask --sections` 0/1/2/1000000/1000001/-1/abc and GET ?sections= 20-digit/1000001/-5/empty/1e3/%00/Arabic digit (422 naming 1000000 above the bound); uk Home sub-cent notice "від 4 до 12 викликів моделі, до сплати не більше $0.01" at 390 (ui-check clean), Home and Set up ui-check en/uk 1280+390 clean. Re-ran mutation drop the Unavailable exemption (test_errors fails); found the basis-line singular had no biting test and added one (e0c3853), plus a real-app log assertion on the loading recall (9953c58). Full suite 2715 passed in 53 s. Followups: dev/backlog/E080-followups.md.
- 2026-11-15 po: accepted at 9953c58. The serve log is one warning line per loading recall, a real fault keeps its traceback, the estimate edges read right in en and uk, and docs/api.md names the bound. qa's four copy minors ("about 1 model calls", unformatted large numbers, 400 vs 422 at the two ends, api.md reflow) stay in backlog/E080-followups.md.
- merged at main 9d5c75b
- 2026-11-15 po: merged at 9d5c75b; outcomes O4, O7 ticked; copy minors stay in backlog/E080-followups.md.
