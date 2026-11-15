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
