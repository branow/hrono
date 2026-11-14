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
- 2026-11-14 dev r1 t1 (993c1ef): real hrono serve on a flask copy, CLI as installed: `tree config rename flask 'bad name!'` prints "A tree name has no spaces or slashes" (201 chars: "at most 200"); good rename with HRONO_HOME holding agent.json that names the tree prints "project entries in <home>/agent.json; export folders...", with no file or another tree only the export folders. Every collection's name field now says "A name has no spaces or slashes" (RegistryName). Server agent.json line only when the server home's file names the tree; dashboard en/uk. CLI has no uk copy. Mutation: agent_file always returns the path -> registry test fails.
- 2026-11-14 dev r1 t2 (5acf580, 8ff4300, ae?): Sources as a card per source at max-width 40rem; ui-check on the copy with two sources over one path and a long name (en, uk; 390/1280, light/dark): 0 problems, 1280 CSS untouched (all in the media block); screenshots dev/evidence/E076/ui, ui-uk. Test: browser test_two_sources_over_one_path_read_as_cards_on_a_phone; mutation: media query to 1px -> fails.
- 2026-11-14 dev r1 t3 (a7345cd): `hrono tree estimate flask --sections -1` -> "sections must be 0 or more, not -1" (server, 400); `--sections 0` -> roughly 0 s; money through usage.present.dollars in the CLI estimate, the CLI insights line and a new `dollars` template filter on the dashboard insights line. Mutations: seconds branch off and dollars off -> 3 tests fail.

- 2026-11-14 dev r1 t4 (d330595): uk Home on the flask copy with a failed run: attention list in Ukrainian, run page restart hint is a faint <p class=hint> under What it did (ui-check 8 views 0 problems, dev/evidence/E076/ui5); dark faint ink #818A95 4.79:1 on surface; SyntaxWarning gone (compileall clean). Mutations: item.label->kind, pool.py escape restored -> tests fail. t5 (8d3767f): briefs counted by topic from the journal, measured not summed, touched excludes retired, old_row one helper. Mutations: touched=len(topics), measured summed -> fail. Fast suite 2463 passed.
- 2026-11-14 qa r1: fail at 88154d8. Drove on flask copies with the real served app and CLI: rename refusals in words (spaces, /, empty, tab, Cyrillic, 201 chars, API and `sources set` too), agent.json named only when its project uses the tree (client and server home, bad JSON ignored); estimate -1 refused, 0 takes 0 s; Sources cards at 390 with two sources over one path, uk Home attention list, run hint and "Topics touched 24 of 24" with 2 retired (ui-check en/uk 1280/390 light/dark, 0 problems; critique.md); no SyntaxWarning; dark faint 4.77:1. Three SIGKILLed flask syncs (fake openai-compatible, gate retries every upper): cut in brief-upper at 2 rows says 3 (14 rows), but cut at 6 rows says 2 (run 1 wrote 17, 18; run 2 brief-upper 19; adopt rewrote 18, 19 and the journal subtraction drops 18), and cut after brief-upper said 1 of 3. qa fixed the finished-stage case (88154d8: a finished brief stage keeps its own count, the journal counts only the cut stage; also stops dropping a finished adopt's count); the cut-stage subtraction goes back to dev. Re-ran dev's touched mutation (fails). Full suite 2672 passed, 1 unrelated flaky (backlog/flaky-test_manual_split.md). Followups: backlog/E076-followups.md.
- 2026-11-14 dev r2 (f567d80): t5 cut-stage count. Each stage records started/ended wall-clock; _briefs_before subtracts only rewrites inside run 2's same-stage window (adopt/repair rewrites stay counted). Test: cut brief-upper, journal 1,2 before, run 2 own 1 (topic 3), adopt rewrote 2,3 -> brief-upper 3, adopt 2 (failed before). Mutation: window end opened to 2099 -> new test fails; windows off -> 2 tests fail. Not re-driven with a real SIGKILL (journal test uses real sqlite). Fast suite 2466 passed.
- 2026-11-14 qa r2: pass at f567d80. Previous blocker fixed: three real SIGKILLed flask syncs (60-file commit, fake openai-compatible, gate retries every upper) cut in brief-upper at 6, 4 and 4 ledger rows all say "brief-upper: 3 briefs written", adopt 2, 24 in all; the 6-row cut is the r1 failing shape (run 1 wrote 17, 18; run 2 brief-upper 19 inside its window; adopt rewrote 18, 19 after it) and the journal matches. Run page shows it, ui-check en/uk 1280/390 light/dark 0 problems (evidence/E076/qa2-en, qa2-uk). Re-ran dev's mutation (window end opened to 2099): the adopt test fails. Full suite 2675 passed, 4 skipped. No fixes. Followups: archive/E076-followups.md (op='insert' still open, minor).
- 2026-11-14 po: review at f567d80: accept. qa r2 drove three real SIGKILLed flask syncs (brief-upper 3, adopt 2 each), Sources cards at 390 en/uk read whole, rename and estimate CLI in words; its one open followup (op='insert') is E077 t4.
- merged at main 115b3e1
