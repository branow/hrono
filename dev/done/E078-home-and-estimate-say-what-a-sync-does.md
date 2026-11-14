---
id: E078
title: Home's moving line and a zero-section estimate say what the sync does
priority: high
kinds: [backend, ui]
depends_on: [E077]
outcomes: [O4, O7]
journeys: [J4, J7]
waits_on: []
---

## Goal
A curator who upgrades hrono reads Home and the estimate CLI to decide
whether the next sync is worth running. Acceptance pass 2 found two lines
that say more than the sync does (O4: every estimate tells the truth).
Home on the flask bench copy says "287 sections move to their
condensation's topic" (bcreg: 378) where the replayed sync changed the
topic of 64 of 290 sections; and `hrono tree estimate flask --sections 0`
prints "about 0 model calls" next to "$0.00 to $1.00" (D45).

## Build on
- `health/upgrade.py` `moving_sections` (the count is right: sections whose
  condensation is not embedded yet, each placed again by it); only the
  words that show it change: `_parts.html` `rewrite_says`,
  `locales/uk/upgrade.json`, `docs/dashboard.md:67`. Rejected: measuring
  the moves on a copy before the sync (it embeds every condensation off
  the request path; too costly for one line, D45).
- `onboarding/estimate.py` `sync`: `expected=0` already makes the figure 0
  for no sections; the high end (`again`, `rewrites`) must follow it.
- `dollar_range` filter (Home and the CLI): a low end under a cent.

## Design
- Home rewrite card, the moving line, one short line at 390 en and uk:
  "287 sections are placed again by their condensation" (singular: "1
  section is placed again by its condensation"). No claim that they move.
  At 390 it may wrap to two lines inside its list item (D46).
- A price whose low end rounds under a cent reads "up to $19.07", not
  "about <$0.01–$19.07", on Home and in the CLI.

## Tickets

### 1 Home says sections are placed again, not moved; a sub-cent low end reads "up to"
Change: the copy above, en and uk; docs/dashboard.md in the same commit.
Done when:
- [ ] on a served copy of the flask bench (`~/hrono-bench/db/hrono.db`),
      Home en and uk shows "287 sections are placed again by their
      condensation" (uk the same meaning), one line at 1280 and one list
      item at 390 (a wrap to two lines is fine, no clipping or overlap;
      D46), light and dark; no "move to their condensation's topic"
      anywhere in `src/` or `docs/`
- [ ] on a webERP `snap-842d073` copy, Home's price reads "up to $..."
      where it read "about <$0.01–$..."; a range whose low end is a cent or
      more still shows both ends
- [ ] the "sections move to a topic that fits them better" line (owed
      moves, measured) is unchanged

### 2 an estimate of a sync with no new section costs nothing at both ends
Change: `sync` drops the high end's topics judged again when `sections`
is 0, and `_said` then says nothing of them.
Done when:
- [ ] `hrono tree estimate flask --sections 0` on the served flask copy
      prints 0 calls, "$0.00" alone, and no "the high end counts" clause;
      same through `GET` of the estimate endpoint
- [ ] `--sections 10` on the same copy prints the same figures and high
      end sentence as main at 4c024fe (paste both outputs in the Log)
- [ ] `--sections -1` is still refused in words

## Out of scope
- `backlog/E077-followups.md` (state hash scope, the checking card reload).

## Tried

## Log
- 2026-11-14 po: created from acceptance pass 2's two gaps (D45).
- 2026-11-14 dev r1: t2 217c273 (now 2136f6f): sync drops the high end when sections is 0. Real app, flask copy: `--sections 0` prints 0 calls, "$0.00", no high-end clause, same JSON from GET; `--sections 10` output identical to before the change ("$0.10 to $1.12", 16 topics clause; main d011bc0 equals 4c024fe here); `--sections -1` refused in words. Mutation: `if sections` -> `if True` fails the ledger and setup tests; old test pinning high end > 0 for a quiet sync rewritten.
- 2026-11-14 dev r1: t1 c5cc989: Home line "287 sections are placed again by their condensation" (en) and uk on flask copy; weberp snap-842d073 copy Home en/uk "up to $19.07" (was "about <$0.01-$19.07"), owed line unchanged; CLI span also "up to". Word "about/up to" is now a {about} parameter on the three Home sentences and the two setup sentences (uk keys updated). ui-check flask Home en and uk: 0 problems; the sentence wraps to two lines at 390 in both (it is the decided text). Mutations: `_up_to` False fails the Home test, CLI `if False` fails the CLI test. Fast suite 2498 passed.

- 2026-11-14 qa r1: head ddeea7e (c5cc989 + one qa test commit). Drove flask bench copy: CLI --sections 0 prints 0 calls and $0.00 alone, no high-end clause, GET same; --sections 10 byte-identical to main 4c024fe served on another copy; -1/abc refused in words (400/422). Home en/uk shows "287 sections are placed again by their condensation" / "287 фрагментів знову розміщуються за їхніми конспектами"; webERP snap-842d073 copy Home en/uk "up to $19.07" / "до $19.07", owed line unchanged; flask "$0.10 to $1.12" keeps both ends. Re-ran dev mutations (if sections -> if True; _up_to off): both fail tests. Added uk tests for both lines (ddeea7e), bite on broken uk strings. ui-check Home+Health, 2 trees, en/uk, 1280/390, light/dark: 0 problems; critique evidence/E078/critique.md. Full suite 2711 passed. Ticket defect: Done when 1 asks for one line at 390 but the decided Design text needs 337 px (en) and 404 px (uk) of the 290 px the card gives at 14px body; wraps to two lines. PO rules: accept the wrap or decide a shorter text. Followups: backlog/E078-followups.md.
- 2026-11-14 po: ruled on qa r1 ticket defect (D46): the decided text stays; at 390 it wraps inside its list item, which meets the amended Done when 1. Nothing left for dev; ready for review.
- 2026-11-14 qa r2: head ddeea7e, no change since r1. Flask bench copy: CLI --sections 0 prints 0 calls, "$0.00" alone, no high-end clause, GET same; --sections 10 "$0.10 to $1.12" with the 16 topics clause; -1 and '' refused in words. Home en/uk "287 sections are placed again by their condensation" (uk same): measured 1 line at 1280, 2 lines inside the list item at 390, no overflow (D46); ui-check Home en/uk 1280/390 light/dark 0 problems. Re-ran mutation if sections -> if True: 2 tests fail. Full suite 2711 passed. Nothing fixed. Followups: backlog/E078-followups.md.
- 2026-11-14 po: accepted at ddeea7e. Home en/uk at 390 and 1280 (qa screenshots) says "287 sections are placed again by their condensation" and webERP "up to $19.07"; the 0-section estimate is $0.00 at both ends. O4 holds. qa's four minors stay in backlog/E078-followups.md.
- merged at main 617a239
