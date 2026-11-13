# hrono

A hierarchical, incrementally updated knowledge base for AI agents.

[![CI](https://github.com/branow/hrono/actions/workflows/ci.yml/badge.svg)](https://github.com/branow/hrono/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/downloads/)

## What it is

hrono reads your sources (git repositories, a GitHub user or organization, a
Bitbucket workspace, a repository's GitHub conversations, Confluence, Notion),
splits them into sections, embeds
them, and clusters them into a tree of topics. Each topic carries a brief: an
LLM-written summary of what it holds. Briefs of briefs climb to a single root.
An agent uses the tree two ways: **recall** hands it the passages that answer a
question, with provenance, and **explore** lets it walk the briefs from the
root down to the files it needs.

The differentiator is **incremental update**. When a source changes, hrono
re-reads only what moved, re-places only the affected sections and rewrites
only the briefs whose inputs changed. A one-file commit costs a handful of
model calls, not a rebuild.

hrono is one binary, `hrono`. `hrono serve` is a long-running HTTP server that
owns the SQLite database, all compute and all LLM calls. Every other
subcommand is a thin HTTP client of that server, and so is the web dashboard
at `/ui`.

## Quickstart

With hrono installed (below) and a repository of a few dozen files or more:

```sh
hrono admin new-key --out hrono.key     # the key every secret is encrypted under
hrono serve --key-file hrono.key        # prints a bootstrap admin token, once
```

In a second terminal:

```sh
hrono profile add local --server http://127.0.0.1:8080   # prompts for the token

hrono connections set claude -f - <<'EOF'
{"name": "claude", "provider": "claude-code", "auth": {"method": "none"}}
EOF

hrono models set emb -f - <<'EOF'
{"name": "emb", "kind": "embedding", "connection": null,
 "model": "sentence-transformers/all-MiniLM-L6-v2"}
EOF

hrono models set writer -f - <<'EOF'
{"name": "writer", "kind": "text", "connection": "claude", "model": "sonnet"}
EOF

hrono sources set repo -f - <<'EOF'
{"name": "repo", "type": "git",
 "url": "https://github.com/you/your-repo.git", "auth": {"method": "none"}}
EOF

hrono tree maintain default      # the cold, full build; prints a job id
hrono jobs watch <job-id>        # follows it until it ends
hrono recall default "how does the authentication flow work"
```

After the sources change, `hrono tree sync default` applies only the diff.
That is the everyday command.

Prefer the browser? Sign in to `http://127.0.0.1:8080/ui` with the bootstrap
token. Its Set up page walks a new install from a connection to a built tree.

Back up the key file. Without it every stored secret is unreadable: hrono
starts, and nothing it encrypted opens.

## Install

hrono is not yet published to PyPI; install it from source. You need Python
3.13+, [uv](https://docs.astral.sh/uv/) and `git`. The `claude-code` provider
also needs the `claude-code` extra (the Claude Agent SDK) and the `claude` CLI,
installed and signed in.

```sh
git clone https://github.com/branow/hrono.git
cd hrono
uv sync --extra embed --extra cluster --extra claude-code
source .venv/bin/activate        # or prefix each command with `uv run`
```

The extras are heavyweight (torch, umap-learn, hdbscan; several GB together,
and the Agent SDK carries its own copy of the CLI) and opt-in. Without `embed`
the embed stage fails with "in-process embedding backend is not installed";
without `cluster` the build stops at clustering with the matching message;
without `claude-code` a call on a `claude-code` connection fails naming the
extra to install.

The first build downloads the embedding model weights from Hugging Face, so it
needs network access. Clustering needs at least 12 sections; a toy source of
two small files stops with "too few sections".

## Concepts

- **source**: a place hrono reads. Registering one pulls nothing; a sync does.
- **section**: about 10 KB of one file; the unit hrono clusters and an agent
  reads when it explores.
- **passage**: about 800 B; the unit recall returns. A section reassembles
  byte-identically from its passages.
- **topic**: a group of sections, or of other topics, with a **brief** that
  summarizes it. Topics nest up to one root.
- **tree**: the topics over a named set of sources. One server can hold
  several; `default` always exists.
- **sync** brings a built tree up to date incrementally; **maintain** builds
  one from scratch.

The full vocabulary is in [GLOSSARY.md](GLOSSARY.md); the dashboard carries
the same at `/ui/guide`, with this install's numbers.

## The CLI

| Command | What it does |
| --- | --- |
| `hrono serve` | Run the server (`--host`, `--port`, `--key-file`, `--db`). |
| `hrono profile add\|list\|use\|current\|set-token\|rm` | Manage client profiles. |
| `hrono connections\|models\|prompts\|sources list\|get\|set\|rm` | Manage the registry; `set` reads JSON from `-f` or stdin. |
| `hrono tree config list\|get\|set\|rm` | Manage trees and the sources each maps; `rm` says what it will delete before it asks. |
| `hrono tree config rename <old> <new>` | Rename a tree; its topics, runs and history follow, with no model call. |
| `hrono tree maintain <tree>` | Build a tree from scratch. |
| `hrono tree sync <tree>` | Bring a built tree up to date incrementally. |
| `hrono tree review <tree>` | Run the insights reviews a tree owes. |
| `hrono tree export <tree> --out <dir>` | Write the tree as a folder of Markdown (`--levels` sets the hop limit, default 4). |
| `hrono tree pending <tree>` | List sections not yet placed in a topic. |
| `hrono jobs list\|get\|watch\|cancel` | Inspect and control background jobs. |
| `hrono recall [tree] "<question>"` | Return the passages that answer a question (`--limit`, `--json`). |
| `hrono usage` | Tokens, model time and cost by run, model, upstream model, user or day. |
| `hrono admin new-key\|reset-token` | Local recovery; acts on the database file, needs no token. |
| `hrono reset` | Wipe the local database after a confirmation. |

`hrono recall "question"` with no tree name uses the profile's
`--default-tree`, or `default`.

Exit codes: 0 ok, 1 failure, 2 usage, 3 server unreachable or timed out,
4 unauthorized or forbidden, 5 not found. `hrono jobs get` and `watch` exit 1
for a job that failed or was canceled. Both print what a finished run did, one
line per count (for example `1 section left for the next run, its call did not
finish`), then one line per stage of a sync or maintain that did something
(`brief: 1 topic left for the next run, ...`), above the raw result.

### The export an agent reads

`hrono tree export` writes the tree as Markdown an agent can walk without a
server: `root.md` and one directory per topic named by its subject, each
holding that topic's `brief.md`. It holds briefs only, never copies of the
source: an index entry names a few files beneath it, and a leaf ends with
`## Sources`, the repo-relative path of each file it covers with its source
and version, for the agent to open in its own checkout. However deep the
stored tree is, the export is at most `--levels` hops from root to a leaf's
sources. The dashboard's Export page has ready-to-paste commands for wiring an
agent to a tree.

## Use it from Claude Code

The repository ships a Claude Code plugin in [`plugins/hrono`](plugins/hrono):
it attaches recalled passages to every prompt, tells each session where the
map is, and gives Claude a skill for walking it.

```
/plugin marketplace add branow/hrono
/plugin install hrono@hrono
```

It needs the `hrono` CLI on the PATH with a signed-in profile. Then, in a
project, ask Claude in plain words:

1. "Connect this project to hrono tree `my-tree`." Claude writes the
   project's entry in `~/.hrono/agent.json`.
2. "Export the hrono map." Claude runs `hrono tree export --replace` into the
   project's map folder.
3. Ask anything. Passages that match each prompt are attached automatically;
   for how things fit together, Claude walks the map from `root.md` down to
   the source files.

"Turn off hrono recall" switches the automatic recall off for that project;
re-export after the tree changes. Settings and internals:
[`plugins/hrono/README.md`](plugins/hrono/README.md).

## The dashboard

<!-- screenshot: docs/images/dashboard.png -->

`hrono serve` also serves a dashboard at `/ui`, from the same process and the
same API. Sign in with the token the CLI uses; a reader sees read-only views
and controls a role cannot use are absent as well as refused. It is
server-rendered HTML with no build step, every view is a shareable URL, and
everything is reachable from the keyboard.

Home shows whether the tree is up to date and what is running. Map, Outline,
Find and Ask are the ways into the knowledge. Runs, Health and Usage show what
the pipeline did, what needs a person, and what it cost. Set up, Settings and
Access cover installation, configuration and who may sign in.

The page-by-page guide is in [docs/dashboard.md](docs/dashboard.md).

## Configuration

### LLM providers

A model points at a connection, and the connection's provider decides what a
build costs. Supported providers: `claude-code`, `anthropic`, `openai` and
`openai-compatible` (Ollama, vLLM, LM Studio and similar servers).

- `claude-code` needs no API key and bills through your Claude subscription.
  Use it to try hrono and for incremental syncs, where a few changed sections
  cost a few calls. hrono drives Claude Code through the Claude Agent SDK
  with tools, thinking and your own customizations off. Each call starts a CLI
  process and takes seconds (4 to 30 s measured), so a first build over a
  large corpus is slow: the condense pass over 421 sections took about 70
  minutes.
- `anthropic` bills per token to an API key and pays for the content rather
  than the harness. Use it for a first full build over a large corpus:

  ```json
  {"name": "api", "provider": "anthropic",
   "auth": {"method": "api-key", "key": "sk-ant-..."}}
  ```

Models can be assigned per role (`condense`, `brief`, `brief-upper`, `judge`),
so the condense model can use `anthropic` while everything else stays on
`claude-code`. A one-model install needs no roles.

### Insights (optional)

A strong model can review the biggest topics of a tree and write what it finds
into their briefs. Off by default, because each review is billed: about $2.80
a topic at API prices, a review and the extend call (a subscription is not
billed per token).

1. Add a model with the role `insights` (`hrono models set opus -f opus.json`,
   `"role": "insights"`, usually on an `anthropic` connection or `claude-code`).
   Without one, nothing is reviewed.
2. Turn it on for the tree: in the dashboard, Settings, Trees, edit the tree,
   switch Insights on (or `"insights": true` and an optional
   `"insights_threshold"` in the tree's config, `hrono tree config set`). A line
   under the switch names the topics it would review, the root included, and
   the cost.
3. Press **Review now** next to that line, or run `hrono tree review <tree>`.
   It reviews those topics, bottom-up and the root last; with none due it
   says so and calls no model. It runs `settle`, so a tree that has drifted
   enough to need one is first re-clustered and re-briefed. The command
   follows the run and prints how many topics it reviewed and what it found,
   or why the run failed.

After that, a `sync` reviews a topic again only when it rewrites that topic's
brief or the topic first reaches the threshold; a sync that changes nothing
calls no model. Each finding on a topic's page links the file at the version
the review read.

Every `set` is validated before it is stored: a connection against its
provider, a local embedding model by loading its weights, a text model by one
trivial call. `hrono connections get <name>` shows a stored config with its
secrets masked.

### Sources

Source types: `git`, `github-user`, `bitbucket-workspace`, `confluence`,
`notion` and `github-threads` (a repository's issues, pull requests and
discussions, one page per thread, without diffs; `until` cuts them at a date). A git source can be scoped to part of a repository with
`filter.only`, a whitelist of globs applied before anything else:

```json
{"filter": {"only": ["src/payments/**", "src/auth/**"]}}
```

`filter.exclude` removes paths and `filter.include` re-admits files the
built-in ignore list caught; neither is a whitelist.

### Where data lives

The server's database is `.hrono/hrono.db`, **relative to the directory you
start it from**; `serve` prints the resolved path first. Pin it with `--db` or
`HRONO_DB`. The client profile lives under `~/.hrono`.

### Environment variables

| Variable | Meaning |
| --- | --- |
| `HRONO_DB` | Database path for `serve`, `reset` and `admin` when `--db` is not given. |
| `HRONO_HOME` | Where the client profile lives (default `~/.hrono`). |
| `HRONO_MASTER_KEY` | The master key, instead of `--key-file`. |
| `HRONO_TOKEN` | The token `profile add` and `profile set-token` read when `--token` is not given. |
| `HRONO_LLM_CONCURRENCY` | Concurrent LLM calls per operation (default 4). Writes stay serial. |

### Recovering access

The bootstrap token is shown once. To reissue it, on the machine that holds
the database file:

```sh
hrono admin reset-token admin        # prints a fresh token, once
hrono profile set-token local        # records it on the existing profile
```

A lost master key is not recoverable. `hrono reset` wipes the database and the
synced source caches after a confirmation, and refuses while a server holds
the file; the next `hrono serve` starts clean.

## Status

hrono is alpha software. Ingest, clustering, briefs, recall, export,
incremental sync, manual edits, the dashboard, usage accounting and master-key
rotation all work and are covered by tests. Interfaces may still change
between releases. Large corpora are the open frontier: recall costs about
0.011 ms per passage per query, so a few hundred thousand passages is the
first size worth re-measuring.

## Documentation

- [docs/README.md](docs/README.md): the documentation index.
- [docs/architecture.md](docs/architecture.md): how hrono works.
- [docs/api.md](docs/api.md): the REST API and CLI reference.
- [docs/dashboard.md](docs/dashboard.md): the dashboard, page by page.
- [docs/evaluations/](docs/evaluations/): runs against real corpora, with
  logs, findings and metrics.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for setup,
the gate every change passes, and the engineering conventions. Coding agents
start at [AGENTS.md](AGENTS.md). Report security issues privately as described
in [SECURITY.md](SECURITY.md).

## License

[Apache-2.0](LICENSE). Copyright 2026 Orest Bodnar.
