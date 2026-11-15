# The dashboard

`hrono serve` serves a web dashboard at `/ui`, from the same process and the
same API as the CLI. This page walks through it page by page.

## Signing in and roles

Sign in with the same token the CLI uses. It is held in an HttpOnly,
SameSite=Strict cookie and resolved by the same role check every API route
uses. A reader sees read-only views; controls a role cannot use are absent as
well as refused.

The dashboard is server-rendered Jinja with no build step and no JavaScript to
vendor. The map, runs, health checks, activity log and config tables are plain
HTML, and every view is a URL you can paste to someone else.

## The menu

The bar has seven sections: Home, Map, Ask, Runs, Health, Export and Settings.
A section with more than one page shows them in a strip under the bar:

| Section | Pages |
|---|---|
| Map | Map, Search, Outline |
| Ask | Recall, Agent demo |
| Runs | Runs, Changes, Usage |
| Settings | Settings, Access (admin only) |

The Guide is the `?` beside your name. The sections and their pages are one
table in `server/ui/__init__.py` (`SECTIONS`), which draws the bar, the strip
and the current-page mark.

## Language

The dashboard reads in English or Ukrainian; the EN/UA button in the bar
switches it and a cookie remembers the choice. Every string a page shows is
written in English and wrapped for translation, and the Ukrainian is in
`src/hrono/server/locales/uk/`, one file per area, using the terms in
[GLOSSARY.md](../GLOSSARY.md#in-ukrainian). A test fails on English left
unwrapped in a template and on a wrapped string with no Ukrainian.
Model-written text (names, briefs) and identifiers stay as they are, and the
API and the CLI stay English.

## Keyboard access

Everything is reachable from the keyboard. The first Tab stops on a "Skip to
content" link; on the map, a second one skips to the outline, a plain list of
the topics. `/` focuses Search from anywhere that is not a text field. The
tree switcher opens with Enter and folds with Escape. On the map, Tab walks
the topics in drawing order, a ringed disc shows where you are, and Enter
opens the topic and moves focus into its panel.

## Home

Home answers four questions:

- **Is the tree up to date?** Each git source says when it was last read, at
  which commit, and whether its remote has moved on since (asked with
  `git ls-remote`, at most once a minute).
- **Is anything running?** Live, from the same event stream as Runs.
- **What did the last run do?**
- **Does anything need a person?**
- **Will the next sync rewrite something?** After an upgrade that changed the
  brief prompt, or moved a tree's sections to be placed by their condensations,
  the first sync rewrites briefs for a source that did not change. Until it has
  run, Home says how many briefs were written by an older prompt (or another
  model), how many sections are placed again by their condensation (one short
  line; the sync places them, and does not say they move), and the model calls
  that costs (a topic repair will shed sections from counts too, once, as
  itself), with the money as billed or as a subscription estimate, never as
  spend. A price whose low end is under a cent reads "up to $X", not a range.
  A tree stored by older code can also owe section moves that no sync has
  measured yet: Home says "N sections move to a topic that fits them better",
  decided by the sync's own section pass run on copies
  (no model call), and the calls and money are a
  range, from the judge reading each topic the moves touch and keeping every
  brief to a full panel and a brief written up to three times, plus, on a
  tree with insights on, a review and an extend call for each topic the
  insights rule would review again once those briefs are written (priced as a
  build prices its insights calls). Health says it
  too, in the brief line ("Every topic has a brief that holds; the next sync
  moves 10 sections"). It links to Health. The line is gone once the briefs
  are current and the moves are made, and a second sync with nothing changed
  costs nothing. The answer takes seconds on a big tree, so neither page works
  it out: a background thread of the server does, after a server start, after
  a sync, maintain or settle, and when a page finds none for the tree's state
  while no run is waiting or working (what a run writes would leave the
  answer stale at once). It is no run (Runs never lists it) and holds no write lock. It keeps the
  answer in the database under a hash of what it read (the tree's members,
  briefs, pins and settings), so a restart finds it and a changed tree never
  shows the old one. Until it is there the card reads "Checking what the next
  sync rewrites..." and the page asks again every few seconds; while Home
  follows a run of the tree it asks again when the run ends instead.

Every empty state offers its next step as a button, and every action returns
to the page it came from saying what it did.

## Topics

A topic's page opens with a breadcrumb from the root, then who wrote its brief,
when, and with how many tokens; hashes are behind Details.

- **Previous versions.** A replaced brief, by a run or by hand, is kept (the
  last 5 per topic), each saying who wrote it and what replaced it, with a line
  diff against the current one. Saving a brief unchanged keeps nothing.
- **Insights.** A topic an insights review extended shows an "extended by
  insights" chip under its brief with the model and the date, and "What
  changed" opens the cheaper brief it extended, diffed against the current
  one (the cheaper brief of the latest run of reviews is always kept, however
  many reviews ran). Findings lists what the review found: the statement, how
  sure the model is, where the briefs state it, and each file with its lines
  (linked to the file at the synced commit when the source has a git host),
  with what it checked and dropped folded away. A pinned topic keeps its
  findings and says they were not applied; a review with nothing to add says
  so; a run that failed on the topic links the run and says the brief is
  unchanged, and the heading then carries no count. The confidence is a chip
  for its level word (high, medium, low) and the model's own sentence as
  wrapping text beside it. A topic never reviewed shows none of it. Readers see all of it.
- **Sections.** Each shows where it starts (heading, lines, size), worst fit
  first, filterable by path and paged. A section from a repository on
  github.com, gitlab.com or bitbucket.org links to its file at the synced
  commit, on its lines; any other source shows the path alone.
- **Edit and Structure** (admins). Edit changes the name, brief or note;
  Structure reparents, merges, dissolves or splits. Each says what it will
  change before it runs. Moving a section is on the section.
- **Undo.** Edit offers Undo for the topic's latest name, brief or note. It
  says what will change, asks for confirmation and restores the old value. An
  undone brief rewrite goes back to the model and prompt that wrote it, when
  hrono kept them. Structural changes are not undone.
- **Edits.** Every manual edit stays listed, for readers too: what it was, who
  made it, when, and an "undone" tag on those put back.

## Find, Outline and Files

Find is for when you know a word or a file rather than where it sits on the
map. The search box in the top bar looks for every word you type in topic
names, briefs, file paths and file text, grouped by kind. It matches words and
their prefixes and is not semantic; a question in your own words belongs to
Ask.

Outline shows the whole tree as a collapsible list, with each topic's size and
whether recall can answer from it, and stays readable at hundreds of topics.

Files takes a path, or the start of one, to the sections cut from it and the
topic each was filed under. A section waiting to be filed says it is parked; a
path outside the tree's sources says it is not ingested.

## Ask

Ask takes a question in your own words and shows the passages recall would
hand an agent, each with its source, score and topic. When nothing clears the
confidence floor it says so and names topics to explore instead.

The last six questions are kept in this browser only (a cookie, for a day),
each with a compact snapshot of what it returned. Ask one again after a fix and
every passage is marked new, changed, moved from a rank, or the same, and the
ones that dropped out are listed.

## Demo

Demo shows an agent answering from the tree, step by step, as the plugin
would run it in a real session: the recall the hook attached, the prompt the
model received, every map page and source file it opened, lit on the map
beside it, and its answer. Follow-up questions continue the conversation.

It runs on a text model already set up in Settings, picked by its connection
(claude-code, anthropic, openai or openai-compatible), and reads the tree's
kept export, so the tree must be exported first. Asking needs the writer role,
and each call is recorded in Usage. The agent's two tools, `open_topic` and
`open_source`, stand in for the file tools a real agent uses on the export
folder and its own checkout; the page says so.

## Health

Health lists each problem with its fix beside it. An admin can place a waiting
section into its nearest topic or a chosen one, move a section that was placed
without a score (both placements are held by hand, so a sync leaves them in
place), rewrite one stale brief, and hand back any hand edit. Each item says
whether automation will fix it or a person must. A reader sees the same lists
with no controls. When the next sync will rewrite briefs (see Home), a first
card lists them, each with why: written by an older prompt or by another
model.

## Runs and Usage

Runs shows every job live: status, progress, sub-steps and spend, split by
stage. A failed run says what stopped it and what to do next, and can be
retried with one click.

A job that ran again after a server restart or a crash shows the whole job's
counts, not the second run's: condensations from the usage ledger, briefs by
the topic (a brief the gate sent back and had written again counts once) and
the tree's diff from the change journal, finished stages added up; a count of
the tree (sections measured) is the last run's, not a sum. When a judge,
propagate, upper or repair stage was cut by the restart, its counts start
there and the page says, as a faint hint under What it did, "Counts since the
restart at <time>"; `hrono jobs get` prints the same line.

A run that changed the tree says what it changed: how many of the tree's
topics it touched (retired ones left out, the total is the topics it has now), which ones (new, rewritten, regrouped or retired, lit in
the tree), and the sections added and removed. An admin can revert it, which
puts the tree back exactly as it was before the run; syncing again replays
the same change, so a sync can be shown as often as needed. Only the newest
run that changed anything can be reverted, and only while nothing runs.

Usage, open to every role, adds spend up by day, model, run and person; the
insights model is a row of its own, with its calls and spend. For a
writer or admin it also shows the questions agents asked through recall: the
last 10,000 per tree are kept, with a count per day over the last 30 days, the
share recall was not confident about, and the latest questions, each unsure one
linking to Ask. Questions asked on the Ask page are not counted. A
subscription's figure is marked as an estimate and never added to metered
spend.

## Export

The Export page previews the export's shape (levels, pages per level, widest
page, file count) for a chosen hop limit and downloads it as one archive. Its
Connect an agent block has ready-to-paste commands for the CLI and `curl`
calls to recall and the export, filled with this server and tree. The token
in them is the placeholder `YOUR_TOKEN`; mint a real one on the Access page.

## Set up

Set up is the path for a new install, reached from Home while the tree is
empty and from Settings to add a git source. Four steps, each a real form over
the registry:

1. **A connection**, tested against its provider before it is saved, so a
   wrong key is refused in the provider's own words and nothing is stored.
2. **The models**: an embedding model and one text model per writing role,
   each asked one small question before it is stored.
3. **A source**, fetched, then previewed: the files the filter keeps, the
   largest, and what it leaves out and why. The preview uses the same filter
   ingest uses and makes no model call.
4. **An estimate** of model calls, tokens, time and cost, with its basis
   stated, ending in the build. The cost is a range (`hrono tree estimate
   <tree>` prints the same figures); every stage is counted, the second asks
   of lookup briefs and insights included, from this tree's own ledger when it
   has one.

A step is done when the registry says so, so leaving halfway and coming back
resumes where you stopped. Nothing is built until the last step.

## Settings

Settings shows one collection at a time (trees, sources, connections, models,
prompts) as a table, with each form field labelled and explained. It says at
the top whether the registry is complete enough to build, and a delete or a
reset shows what it would leave stale before you confirm it. Deleting a tree
says "Deletes tree <t>: N topics, M briefs, K runs of history." and deleting a
source says "Deletes source <s>: N sections from trees <a, b>."; a source a
tree lists is not deleted, the page names each such tree as a link to its
settings and offers no button. On an existing tree's form the Name field
renames it: the topics, runs, activity and health follow, and the page says
what outside the server still uses the old name (the `agent.json` of the
home, only when a project uses the tree, and export folders). The rest of the
form is checked first, so a rename sent with an invalid field changes nothing. A taken name, a name that is not one or a
running job shows as an error on the field, in the page's language.

The sources table has a Trees column: each tree that lists the source, as a
link to that tree's settings; "all trees: <name>" for an unscoped tree, which
reads every source; "no tree reads this source" when none does. It shows the
sources the picked tree reads, with a line to "Show all N sources"
(`?all=1`) and back. Two sources over one repository address each carry
"same location as <other>". On a phone the table becomes a card per source:
name and trees on the first line, the location on its own line, whole and
wrapped (a table cuts a long value, and the whole is its tooltip), with the
"same location" mark under it, then Type, Access and Which files, each
labelled; nothing scrolls sideways.

A tree's form carries the insights switch and its threshold. A line beneath
them says what turning it on would cost, from the same dry run as `PUT
?dry_run=true`: how many topics would be reviewed and about how much at API
prices ("Off: no reviews, no cost" when off). It follows the unsaved fields
and saves nothing; on a subscription it says that nothing is billed per call.
When the saved settings have a review due and a model has the role, a "Review
now" button beside the line queues `settle` and opens the Runs page on it,
which says the reviews started;
with nothing due the line says every topic over the threshold has been
reviewed and a sync reviews one again when it rewrites its brief (no billing
note, no button). A finding's confidence is a chip (high, medium-high, medium,
low-medium, low); backticked identifiers show as code. A
finding's evidence links the file at the version the review read, "version
not recorded" on older findings.

A brief prompt's form can preview the edit on one topic: "Preview on topic"
runs the unsaved prompt over that topic's inputs with the model a real brief
uses, and shows the result beside the current brief. Nothing is saved, and the
run is counted on Usage like any other.

Values set by the server's environment (version, database path,
`HRONO_LLM_CONCURRENCY`) are shown read-only.

## Access

Access is the admin-only page for who may sign in: list people with their
roles, add one (the new token is shown once and stored only as a hash), change
a role, reissue a token or delete a person. The last admin can be neither
deleted nor demoted, here or through the API.

The master key can be rotated from the same page, which says how many secrets
it re-encrypted. The running server switches to the new key at once; update
the key file before the next restart.
