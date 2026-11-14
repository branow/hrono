"""The ``hrono sources|connections|models|prompts`` command groups.

One group per registry collection, all built from the SAME factory: a
collection is only a name here, exactly as it is only a descriptor on the
server. Registering a source must not need hand-written curl, which is not a
product surface — it is the absence of one.

``set`` reads its config as JSON from a file or stdin and PUTs it, so a config
is declarative: say what it IS and get that, whether or not it was there before
(the server's PUT creates), with a budget long enough for the validation the
server runs first, and a timeout that names the command which shows whether the
write landed. ``rm`` deletes, except for a seeded default, which the server
resets rather than removes.

Secrets are never printed: what comes back from the server is already masked,
and nothing here un-masks it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated

import typer

from hrono.client.http import from_profile
from hrono.usage.present import dollars

# ``set`` is not a CRUD write: the server validates what it is given before
# storing it — a connection against its provider, a local embedding model by
# LOADING ITS WEIGHTS (13.3s measured cold, more on a slower disk or a larger
# model). The client's 10s default is for reads and falls under that, so a
# write that landed would report a timeout. The same
# budget recall's cold path has, for the same cost.
WRITE_TIMEOUT = 120.0


def _read(source: Path | None) -> dict[str, object]:
    """The config to write: a JSON file, or stdin when no file (or -) is
    given."""
    if source == Path("-"):
        source = None
    if source is None and sys.stdin.isatty():
        # without this, `set` at a terminal just sat there looking hung
        typer.echo(
            "Reading config from stdin — paste the JSON object, then press "
            "Ctrl-D. (Or pass -f <file>.)",
            err=True,
        )
    text = source.read_text() if source is not None else sys.stdin.read()
    body = json.loads(text)
    if not isinstance(body, dict):
        # BadParameter renders as a clean usage error; a bare TypeError was a
        # traceback.
        raise typer.BadParameter(
            "config must be a JSON object, not a list or a scalar"
        )
    return body


def _impact_text(said: object) -> str:
    """A dry run's answer in words; nothing was written."""
    body = said if isinstance(said, dict) else {}
    lines = ["Nothing was written."]
    for hit in body.get("affected_trees", ()):
        stale = hit["stale"]
        lines.append(
            f"{hit['tree']}: {stale['nodes']} topic(s) to rewrite. "
            f"{hit['reason']}"
        )
    reviews = body.get("insights")
    if isinstance(reviews, dict):
        lines.extend(_insights_text(reviews))
    elif len(lines) == 1:
        lines.append("No tree is affected.")
    return "\n".join(lines)


def _insights_text(reviews: dict[str, object]) -> list[str]:
    cost = reviews["estimated_cost"]
    if not reviews["on"]:
        return ["Insights are off: no passes, $0."]
    lines = [
        f"Insights: {reviews['count']} pass(es) at {reviews['threshold']} "
        f"characters, about {dollars(cost['usd'])} ({cost['basis']})."
    ]
    lines.extend(
        f"  topic {one['topic']} {one['name']!r}, level {one['level']}, "
        f"{one['characters']} characters unreviewed"
        for one in reviews["passes"]
    )
    if "note" in reviews:
        lines.append(str(reviews["note"]).capitalize() + ".")
    return lines


def build_app(collection: str) -> typer.Typer:
    """The command group for one registry collection."""
    group = typer.Typer(
        add_completion=False, help=f"Manage {collection} configuration."
    )

    @group.command("list")
    def list_items(
        as_json: Annotated[
            bool,
            typer.Option("--json", help="Print the full rows as JSON."),
        ] = False,
    ) -> None:
        """List every configured item in this collection."""

        rows = from_profile().get(f"/{collection}")
        if as_json:
            typer.echo(json.dumps(rows, indent=2))
            return
        names = (
            [row.get("name") for row in rows] if isinstance(rows, list) else []
        )
        typer.echo("\n".join(str(name) for name in names) or f"no {collection}")

    @group.command("get")
    def get_item(name: str) -> None:
        """Print one item's configuration, secrets masked."""

        item = from_profile().get(f"/{collection}/{name}")
        typer.echo(json.dumps(item, indent=2))

    @group.command("set")
    def set_item(
        name: str,
        file: Annotated[
            Path | None,
            typer.Option(
                "-f",
                "--file",
                help="JSON config file; omitted or -, the config is read "
                "from stdin.",
                exists=True,
                allow_dash=True,
                dir_okay=False,
                readable=True,
            ),
        ] = None,
        dry_run: Annotated[
            bool,
            typer.Option(
                "--dry-run",
                help="Write nothing; say what saving would do.",
            ),
        ] = False,
    ) -> None:
        """Create or replace an item from a JSON config (file or stdin)."""

        body = _read(file)
        body.setdefault("name", name)
        if dry_run:
            said = from_profile().put(
                f"/{collection}/{name}?dry_run=true",
                body,
                timeout=WRITE_TIMEOUT,
            )
            typer.echo(_impact_text(said))
            return
        from_profile().put(
            f"/{collection}/{name}",
            body,
            timeout=WRITE_TIMEOUT,
            check=f"hrono {collection} get {name}",
        )
        typer.echo(f"Wrote {collection}/{name}.")

    @group.command("rm")
    def remove(
        name: str,
        force: Annotated[
            bool,
            typer.Option("--force", help="Skip the confirmation prompt."),
        ] = False,
    ) -> None:
        """Delete an item; a seeded default is reset rather than removed.

        Asks first: one mistyped name deletes a connection with its encrypted
        secret, or a source with everything ingested from it downstream.
        """

        client = from_profile()
        if not force:
            # the same refusals and counts as the delete, nothing written
            said = client.delete(f"/{collection}/{name}?dry_run=true")
            note = said.get("note") if isinstance(said, dict) else None
            if note:
                typer.echo(f"Deletes {note}.")
            if not typer.confirm(f"Delete {collection}/{name}?"):
                typer.echo("Aborted; nothing was changed.", err=True)
                raise typer.Exit(1)
        result = client.delete(f"/{collection}/{name}")
        reset = isinstance(result, dict) and "reset" in result
        verb = "Reset" if reset else "Deleted"
        typer.echo(f"{verb} {collection}/{name}.")
        note = result.get("note") if isinstance(result, dict) else None
        if note:
            typer.echo(f"Removed {note}.")

    return group
