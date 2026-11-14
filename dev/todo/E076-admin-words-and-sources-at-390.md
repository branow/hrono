---
id: E076
title: rename, Sources and the estimate read right in the CLI and at 390
priority: medium
kinds: [ui, backend]
depends_on: [E073]
outcomes: [O6, O7]
journeys: [J1, J3, J7]
waits_on: []
---

## Goal
An admin renaming a tree or reading Sources on a phone gets words, not a
regex, and a table they can read; a fresh install's first command prints
no Python warning; the CLI estimate refuses nonsense and prints money the
way every other page does. From acceptance pass 1 gaps 3-5 and E073's qa
round-1 followups, and E073's qa round-2 followups (t5).

## Build on
- Server field errors: the rename refusal words E073 t5 gives the
  dashboard ("A tree name has no spaces or slashes"); the CLI prints the
  same words instead of pydantic's details (`client/http.py` error
  formatting): fix it for every 422 with a field message, not only rename.
- `agent.json` path: the profile's home (`HRONO_HOME`), the same helper
  the CLI already uses for the profile; read the file and name it only
  when it holds the old name (`registry/collections/trees.py`).
- Money: `usage.present.dollars` (cents, "<$0.01"), as the dashboard.
- Sources at 390: the stacked-row pattern another settings table already
  uses at 390 if there is one (grep `config.html` and the settings
  partials); else rows as cards, Location on its own line.

## Design
- Sources at 390: per source a card: name and trees on the first line,
  Location on its own line (wraps on `/`), the "same location as <name>"
  mark under it, Access and Which files below; no sideways scroll inside
  the card. 1440 unchanged.
- Run page: "Counts since the restart at <time>" as a faint hint under the
  What it did list, not a list item.

## Tickets

### 1 rename from the CLI says words and the real leftovers
Done when:
- [ ] on the flask copy, `hrono tree config rename smoke 'bad name!'`
      prints "A tree name has no spaces or slashes" (no pattern text); uk
      profile in Ukrainian if the CLI has uk copy, else en
- [ ] with `HRONO_HOME` set elsewhere, a good rename names that home's
      `agent.json` only when it names the old tree; with no such file the
      line names export folders only (transcripts in the Log)

### 2 Sources reads at 390
Done when:
- [ ] Settings > Sources > Show all with two sources over one path at 390:
      name, trees, location and the same-location mark readable without
      sideways scroll; en and uk, light and dark; 1440 unchanged
      (screenshots, ui-check)

### 3 the CLI estimate refuses nonsense and prints money right
Done when:
- [ ] `hrono tree estimate flask --sections -1` is refused naming the
      count; `--sections 0` gives no fixed 40 s time; a high end under
      half a cent prints "<$0.01" (through `usage.present.dollars`)

### 4 a clean first run and readable faint text
Done when:
- [ ] a fresh `uv sync` then `hrono admin new-key --out hrono.key` prints
      no SyntaxWarning (`summarize/pool.py:121`); `uv run python -W
      error::SyntaxWarning -m compileall -q -f src` is clean
- [ ] dark theme faint text is at least 4.5:1 on its background
      (`base.html`), light unchanged
- [ ] the restart hint on the run page reads as a hint (Design), en and uk
- [ ] uk Home's "Needs attention" list names its items in Ukrainian ("topics
      with no usable brief, or a stale one", "runs that failed" are English
      today, `health/triage.py:127,176`); en unchanged; uk Home at 390

### 5 a reclaimed run's stage lines count what was written, once
Change: `archive/E073-followups.md` (qa r2).
Done when:
- [ ] a flask-copy sync SIGKILLed in brief-upper with a fake upper the gate
      retries, reclaimed: the brief-upper line says the briefs written (3),
      not ledger rows (7) (`jobs/earlier.py:28`: distinct nodes briefed)
- [ ] the same run's monitor line counts each section once, not both runs
      summed (`jobs/earlier.py:36`)
- [ ] What it changed after a sync that retired topics never reads "26 of
      24": retired topics are left out of the numerator or the total says
      "now"; en and uk
- [ ] `changes._plain_row` and `server/changed.py:_plain` are one helper

## Out of scope
- New CLI commands.

## Tried

## Log
- 2026-11-14 po: created from acceptance pass 1 gaps 3-5 and backlog/E073-followups.md (D38).
- 2026-11-14 po: t5 from E073's qa r2 followups; t4 gains the uk Home attention items seen on E073's screenshots (D41).
