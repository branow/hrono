# Changelog

All notable changes to hrono are recorded here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `hrono tree config rename`, `POST /trees/{name}/rename` and the Name field
  of a tree's form rename a tree with its topics, runs and history.

### Changed

- Home and Health name the section moves a tree stored by older code owes
  before its first sync, with the model calls and money as a range; the
  misfit check that decides them runs in one matrix product, not a Python
  loop per topic.
- A change in form only (a formatter, import sorter, linter or type-checker
  upgrade) is the verdict `mechanical`: a check that makes no call proves a
  file's syntax is the same, or the judge says so. The leaf's brief stays, its
  members move to the new ones, nothing above is marked. It is counted in the
  run and shown in the activity log with the gate that decided (`ast-equal` or
  `judge`). Leaf briefs now record the section hashes of the files they were
  written from (migration 57 fills the ones that are current), and the judge
  prompt default names `mechanical` (an untouched older default is replaced).
- Removing a tree deletes its topics, briefs and history. Removing a source
  deletes its sections, passages and vectors, and is refused while a tree
  lists it. `hrono ... rm` and the dashboard say what goes before the yes.
- Settings > Sources shows which trees read each source, filters to the
  picked tree (`?all=1` shows every source) and marks two sources over one
  location.
- `POST /jobs` and the dashboard's run doors refuse a tree nobody registered
  (404) for every op, not only `settle`.
- A sync's judge sees what changed in a file a brief looked up (the
  statement, the sections before and after, and their diff) and may answer
  `none`. A `minor` verdict marks only the parent stale; `major` still climbs.
  Topics are judged on the brief stage's pool, and a third vote is asked
  only when the first two differ.
- The judge of a looked-up file sees the lines around each changed place, not
  the head of the changed section, so a change past 6000 characters is read.
- The judge's 16-token cap reaches `openai` (`max_completion_tokens`) and
  `openai-compatible` (`max_tokens`). `claude-code` calls without lookups
  ask for low effort, which cuts the thinking that disabled thinking left.

### Fixed

- Stopping `hrono serve` ends the `claude` processes it started (it waits up
  to 25 s for them) and puts its running job back on the queue; the next
  start finishes it.
- A `claude-code` call that times out (300 s) leaves its section for the
  next run instead of failing the whole condense job; the run says how many
  sections it left.
- A reply cut at the output limit (`max_tokens`, `length`, a content filter,
  or the CLI's "output token maximum") is refused as unfinished and never
  stored as a whole answer. The `openai` and `openai-compatible` default of
  `max_tokens` is now 16000, like `anthropic`. An `openai` reasoning model
  (gpt-5, o-series) gets at least 25000, so the judge's 16-token cap no
  longer eats its verdict.
- The setup page refuses a repository path that cannot be reached with
  "cannot reach repository", even when the path spells an auth word.
- Upgrading a database from before migration 54 keeps its uppers fresh
  whatever the brief wording becomes.

## [0.1.0]

The first release.

### Added

- Ingest from git repositories, GitHub users and organizations, Bitbucket
  workspaces, Confluence and Notion, split into sections and passages.
- In-process embedding and UMAP + HDBSCAN clustering into a tree of topics,
  each with an LLM-written brief, up to a single root.
- Incremental sync: a source change re-reads, re-places and re-summarizes only
  what it affects.
- Recall: the passages that answer a question, with provenance and a
  confidence floor.
- Export of a tree as a folder of Markdown an agent can walk, with a
  configurable hop limit.
- LLM providers: Claude Code, Anthropic, OpenAI and OpenAI-compatible servers.
- One `hrono` binary: an HTTP server that owns the SQLite database, and a CLI
  client for every operation.
- A web dashboard for browsing, asking, health review, manual edits with undo,
  guided setup, settings, access control and usage accounting.
- Role-based access (reader, writer, admin), secrets encrypted at rest, and
  master-key rotation.

[Unreleased]: https://github.com/branow/hrono/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/branow/hrono/releases/tag/v0.1.0
