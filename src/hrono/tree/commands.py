"""The ``hrono tree`` command group — the CLI face of the tree routes.

``hrono tree sync <name>`` is THE operator verb: one command brings an existing
tree up to date after its sources changed. ``hrono tree maintain <name>`` is the
COLD build, for a tree that does not exist yet — they have very different costs
and are deliberately separate commands.

``hrono tree maintain <name>`` POSTs to ``/trees/<name>/maintain`` through the
current profile's client and prints the job id to track. (The spec writes it
kubectl-style as ``tree <name> maintain``; Typer groups put the subcommand
first, and the HTTP endpoint is the canonical interface.)
``hrono tree pending <name>`` reads the incubator pool so a section waiting
outside the tree is visible from the CLI instead of silently absent.
``hrono tree export <name> -o <dir>`` materialises the rendered map under
``<dir>``: every payload path is forced relative before the traversal guard
runs, so a server path with a leading slash lands in the folder instead of
rerooting the export, and a refused entry costs only itself.
"""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer

from hrono.client.http import RequestFailed, from_profile
from hrono.jobs.commands import watch_job
from hrono.registry.collections.trees import agent_file
from hrono.usage.present import dollars

_WHY = {
    "escapes": "write outside",
    "collides": "collide with a path already written under",
}

app = typer.Typer(add_completion=False, help="Build and maintain trees.")


class UnsafePath(Exception):
    """A payload path tried to escape the output directory."""


class NotAnExport(Exception):
    """``--replace`` was pointed at a folder that holds something else."""


@app.command("maintain")
def maintain(name: str) -> None:
    """Build a tree from scratch (the COLD, full, expensive build).

    Use it once per tree, or to rebuild one wholesale. For a tree that already
    exists, 'hrono tree sync' applies only what changed and costs
    proportionally. Prints the job id; follow it with 'hrono jobs watch'.
    """

    result = from_profile().post(f"/trees/{name}/maintain", {})
    _started("maintain", name, result)


@app.command("sync")
def sync(name: str) -> None:
    """Bring a BUILT tree up to date after its sources changed (incremental).

    The everyday verb: it ingests the diff, re-places what moved and rewrites
    only the briefs that are now wrong. For a tree that does not exist yet,
    run 'hrono tree maintain' first. Prints the job id; follow it with
    'hrono jobs watch'.
    """

    result = from_profile().post(f"/trees/{name}/sync", {})
    _started("sync", name, result)


@app.command("estimate")
def estimate(
    name: str,
    sections: Annotated[
        int | None,
        typer.Option(
            "--sections",
            help="For a built tree: how many new sections a sync places.",
        ),
    ] = None,
) -> None:
    """Say what a build (or a sync of --sections) would cost; nothing runs.

    The figures the Set up page shows: calls, tokens, time and a range of
    money. A subscription's money is what the same tokens cost at the API's
    prices, an estimate and never spend.
    """

    query = "" if sections is None else f"?sections={sections}"
    try:
        body = from_profile().get(f"/trees/{name}/estimate{query}")
    except RequestFailed as exc:
        if exc.code != "sections-needed":
            raise
        raise RequestFailed(
            exc.status_code,
            f"tree {name} is built: say how many new sections a sync would "
            "place, as --sections N",
        ) from exc
    if not isinstance(body, dict):
        return
    for line in _estimate_text(name, body):
        typer.echo(line)


def _estimate_text(name: str, body: dict[str, object]) -> list[str]:
    lines: list[str] = []
    if body.get("unread"):
        lines.append(
            "Not counted, not fetched yet: "
            + ", ".join(body["unread"])  # type: ignore[arg-type]
            + "."
        )
    if body.get("elsewhere"):
        lines.append(
            "Not counted, only git sources can be sized here: "
            + ", ".join(body["elsewhere"])  # type: ignore[arg-type]
            + "."
        )
    if "calls" not in body:
        return [*lines, f"Nothing to estimate for tree '{name}' yet."]
    tokens = body["tokens"]
    what = "Syncing" if body["kind"] == "sync" else "Building"
    if body["calls"] == 0:
        lines.append(f"{what} '{name}': no model call.")
    else:
        sections = body["sections"]
        unit = "section" if sections == 1 else "sections"
        lines.append(
            f"{what} '{name}': about {body['calls']} model calls over "
            f"{sections} {unit}, {tokens['input']:,} tokens in and "  # type: ignore[index]
            f"{tokens['output']:,} out, roughly {body['seconds']} s."  # type: ignore[index]
        )
    for key, said in (
        ("metered", "Billed"),
        ("subscription", "At the API's prices, an estimate and not spend"),
    ):
        money = body[key]
        if isinstance(money, dict):
            lines.append(f"{said}: {_span_text(money)}.")
    if body["unpriced"]:
        lines.append(f"No price known for: {', '.join(body['unpriced'])}.")  # type: ignore[arg-type]
    lines.append(f"An estimate: {body['basis']}.")
    return lines


def _span_text(money: dict[str, object]) -> str:
    if money["low"] is None:
        return "unknown"
    low, high = dollars(money["low"]), dollars(money["high"])  # type: ignore[arg-type]
    if low == high:
        return low
    # a low end under a cent is not worth a figure: say the most alone
    return f"up to {high}" if low == "<$0.01" else f"{low} to {high}"


@app.command("review")
def review(name: str) -> None:
    """Run the insights reviews a tree owes, and print what they found.

    Queues a review-only 'settle': it reviews the topics now over the
    threshold, the root last, and calls no model when none is due. It never
    re-clusters or rewrites the tree, even a drifted one. It follows the job
    until it ends and prints its result. Needs the insights model and the tree's
    Insights switch; the cost is shown on the tree's settings page.
    """

    client = from_profile()
    # settle runs on any name and reviews nothing when insights cannot run:
    # say why here, not "nothing is due" (an unknown tree is refused here)
    tree = client.get(f"/trees/{name}")
    models = client.get("/models")
    if not (isinstance(tree, dict) and tree.get("insights")):
        typer.echo(
            f"Insights is off for tree '{name}'; turn it on in the tree's "
            "settings ('insights': true). No model was called."
        )
        raise typer.Exit(1)
    if not any(
        isinstance(m, dict) and m.get("role") == "insights"
        for m in (models if isinstance(models, list) else [])
    ):
        typer.echo("No model has the role insights. No model was called.")
        raise typer.Exit(1)
    started = client.post(
        "/jobs",
        {"op": "settle", "tree": name, "scope": {"review_only": True}},
    )
    job_id = started.get("job_id") if isinstance(started, dict) else None
    if not job_id:
        _started("review", name, started)  # says the server returned no job
        return
    typer.echo(f"Started review job {job_id} for tree '{name}'.")
    watch_job(str(job_id))
    job = client.get(f"/jobs/{job_id}")
    result = job.get("result") if isinstance(job, dict) else None
    typer.echo(_reviewed(result if isinstance(result, dict) else {}))


def _reviewed(result: dict[str, object]) -> str:
    # a drifted tree is re-clustered and re-briefed before any review
    drifted = (
        "The tree had drifted, so it was re-clustered and its briefs "
        "rewritten first. "
        if result.get("settled")
        else ""
    )
    found = result.get("insights")
    if not isinstance(found, dict):
        if drifted:
            return f"{drifted}No review was due."
        return "Nothing is due for review; no model was called."
    line = (
        f"{drifted}Reviewed {found.get('reviews', 0)} topics, extended "
        f"{found.get('extends', 0)}: {found.get('findings', 0)} findings."
    )
    if found.get("note"):
        line += f" {found['note']}"
    failed = found.get("failed")
    if isinstance(failed, list) and failed:
        line += f" Did not finish: {'; '.join(str(f) for f in failed)}."
    return line


def _started(verb: str, name: str, result: object) -> None:
    job_id = result.get("job_id") if isinstance(result, dict) else None
    if not job_id:
        # printing "job None" told nobody anything; this server did not
        # answer with a job, and that is the message.
        typer.echo(
            f"The server accepted the {verb} but returned no job id; "
            "check 'hrono jobs list'.",
            err=True,
        )
        raise typer.Exit(1)
    typer.echo(f"Started {verb} job {job_id} for tree '{name}'.")
    typer.echo(f"Follow it:   hrono jobs watch {job_id}")
    typer.echo(f"Its report:  hrono jobs get {job_id}")


@app.command("export")
def export(
    name: str,
    out: Annotated[
        Path,
        typer.Option(
            "-o", "--out", help="Directory the rendered map is written into."
        ),
    ],
    levels: Annotated[
        int,
        typer.Option(
            "--levels",
            help="Hop limit: links an agent follows from root.md to a "
            "section (at least 2).",
        ),
    ] = 4,
    replace: Annotated[
        bool,
        typer.Option(
            "--replace",
            help="Replace an earlier export in --out instead of writing over "
            "it, so pages of topics that no longer exist go too.",
        ),
    ] = False,
) -> None:
    """Materialize a tree's rendered map into a folder under ``--out``."""

    result = from_profile().get(f"/trees/{name}/export?levels={levels}")
    files = result.get("files", []) if isinstance(result, dict) else []
    if replace:
        written, refused = _replace(out, files)
    else:
        written, refused = _materialize(out, files)
    plural = "file" if written == 1 else "files"
    typer.echo(f"Wrote {written} {plural} to {out}.")
    shape = result.get("shape") if isinstance(result, dict) else None
    if isinstance(shape, dict):
        typer.echo(describe(shape))
    if refused:
        raise UnsafePath(_refusal(out, len(files), refused))


def describe(shape: dict[str, object]) -> str:
    """The export's shape in a sentence or two."""
    pages = shape.get("pages_per_level") or []
    line = (
        f"{shape.get('levels')} hops; pages per level "
        f"{' / '.join(str(n) for n in pages)}; "  # type: ignore[union-attr]
        f"widest page lists {shape.get('widest_page')} entries"
    )
    if shape.get("within_budget"):
        return line + "."
    return (
        f"{line}, over the {shape.get('width_budget')}-entry budget: the hop "
        f"limit was kept, so that page is wide. A higher --levels narrows it."
    )


@app.command("pending")
def pending(name: str) -> None:
    """List the tree's incubator pool — sections parked in no topic yet."""

    result = from_profile().get(f"/trees/{name}/pending")
    pool = result.get("pending", []) if isinstance(result, dict) else []
    for entry in pool:
        typer.echo(f"{entry['path']} (batch {entry['batch']})")
    word = "section" if len(pool) == 1 else "sections"
    typer.echo(f"{len(pool)} pending {word} in tree '{name}'.")


@dataclass(frozen=True)
class Refusal:
    """One entry that was not written, and which KIND of problem it was."""

    path: str
    reason: str  # "escapes" | "collides"


def _refusal(out: Path, total: int, refused: Sequence[Refusal]) -> str:
    """One line that says how many were refused and WHY.

    Not every refusal "would write outside" the folder: a degenerate path
    ("/", ".", "") writes ONTO the folder, and a directory collision writes
    inside it. One blanket reason would tell the user something false about
    their own data.
    """
    kinds: dict[str, list[str]] = {}
    for item in refused:
        kinds.setdefault(item.reason, []).append(item.path)
    parts = [
        f"{len(paths)} that would {_WHY[reason]} "
        f"({', '.join(repr(p) for p in paths[:3])})"
        for reason, paths in sorted(kinds.items())
    ]
    return f"refused {len(refused)} of {total} files: " + "; ".join(parts)


def _replace(
    out: Path, files: list[dict[str, str]]
) -> tuple[int, tuple[Refusal, ...]]:
    """Write the export beside ``out`` and swap it in once it is complete.

    A failed write leaves the earlier export untouched. Only an earlier export
    (a folder holding ``root.md``) or an empty folder is replaced: ``--out``
    pointed at a folder of other files is refused rather than emptied.
    """
    if out.exists() and any(out.iterdir()) and not (out / "root.md").exists():
        raise NotAnExport(f"{out} holds files but no root.md; not replacing it")
    fresh = out.with_name(f"{out.name}.new")
    old = out.with_name(f"{out.name}.old")
    shutil.rmtree(fresh, ignore_errors=True)
    result = _materialize(fresh, files)
    shutil.rmtree(old, ignore_errors=True)
    if out.exists():
        out.rename(old)
    fresh.rename(out)
    shutil.rmtree(old, ignore_errors=True)
    return result


def _materialize(
    out: Path, files: list[dict[str, str]]
) -> tuple[int, tuple[Refusal, ...]]:
    """Write every entry under ``out``; return (written, refusals).

    A leading slash is NORMALISED rather than obeyed: ``out / "/a.md"`` is
    ``/a.md`` to pathlib, which would reroot the whole export out of the output
    folder. An entry is written only if it names a file strictly
    under ``out``: one that escapes, or that lands ON ``out`` itself ("/", ".",
    "" — a directory, not a file), is refused and counted instead. One bad
    entry costs its own file, not the other ninety-three.

    The WRITE is guarded the same way: a payload whose entries collide on
    disk — ``alpha-1/brief.md`` and then ``alpha-1`` — raises ``OSError`` from
    the ``mkdir`` or the write, and an unguarded loop would lose every entry
    after it AND skip the report entirely, which is the same shape the path
    guard above removed. Unreachable from hrono's own renderer (every key it
    emits ends in ``.md``, and a node directory can never equal a section file
    name), so this is robustness against a hostile or buggy server and against
    the filesystem itself.
    """
    out.mkdir(parents=True, exist_ok=True)
    base = out.resolve()
    written = 0
    refused: list[Refusal] = []
    for entry in files:
        target = (out / entry["path"].lstrip("/")).resolve()
        if target == base or base not in target.parents:
            refused.append(Refusal(entry["path"], "escapes"))
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(entry.get("content", ""), encoding="utf-8")
        except OSError:
            # a payload naming a path that collides with one already written
            # (`alpha-1/brief.md` then `alpha-1`) costs its own file, like any
            # other bad entry — not the ninety-three after it.
            refused.append(Refusal(entry["path"], "collides"))
            continue
        written += 1
    return written, tuple(refused)


def rename(
    old: str,
    new: str,
) -> None:
    """Rename a tree: its topics, history and settings follow, no model call."""

    said = from_profile().post(f"/trees/{old}/rename", {"name": new})
    typer.echo(f"Renamed {old} to {new}.")
    # the plugin's settings file is on this machine, like the profile: name
    # the one of THIS profile's home, and only when a project names the tree
    server = said.get("outside", []) if isinstance(said, dict) else []
    outside = [line for line in server if "agent.json" not in line]
    mine = agent_file(old)
    if mine is not None:
        outside.insert(0, f"project entries in {mine}")
    typer.echo(
        f"Still named {old} outside the server: " + "; ".join(outside) + "."
    )
    # the profile this call used is a file on this machine, not the server's
    from hrono.profile.store import Store, config_path

    active = Store(config_path()).current()
    if active is not None and active.default_tree == old:
        typer.echo(
            f"Profile '{active.name}' still has default_tree {old}: change "
            f"it to {new} in {config_path()}."
        )
