"""A sync through `hrono serve` and the CLI, against one fake model server.

The sync's own tests drive the op in process. These drive it the way a user
does: the production app on a real port, the CLI as a client, every model on a
fake openai-compatible server that counts what it was asked. Each test pins a
claim an earlier epic made and a qa scratchpad once checked by hand (E068):

- a changed leaf is judged and re-briefed;
- a sync that changed nothing makes no model call, three times over;
- an unscoped embed pays nothing for a former condense model's body.
"""

from __future__ import annotations

import contextlib
import io
import json
import socket
import sqlite3
import subprocess
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
import uvicorn
from typer.testing import CliRunner

from hrono import cli
from hrono.db.connection import connect
from hrono.ingest import store as istore
from hrono.ingest.identity import content_hash
from hrono.server.app import create_app
from tests.fake_model_server import (
    BRIEF,
    CONDENSE,
    EMBED,
    JUDGE,
    UPPER,
    FakeModels,
    fake_models,
)

KEY = b"WwWl3xBlqaq1ow8o4yUJ8YhAcJl31e9Hrj9UPAILaQE="
THEMES = {
    "billing": "invoice ledger payment refund currency tax receipt",
    "network": "socket packet latency router gateway proxy handshake",
    "storage": "volume snapshot replica shard backup restore journal",
}


RULES = """\
import os
import sys


def refund(invoice, ledger, currency='EUR'):
    total = sum(line['amount'] for line in invoice['lines'])
    if total > ledger['limit']:
        raise ValueError('refund over the limit')
    return {'total': total, 'currency': currency, 'ok': True}
"""
# the same module as a formatter and an import sorter leave it
REFORMATTED = """\
import sys
import os


def refund(invoice: dict, ledger: dict, currency: str = "EUR") -> dict:
    total = sum(line["amount"] for line in invoice["lines"])
    if total > ledger["limit"]:
        raise ValueError("refund over the limit")
    return {
        "total": total,
        "currency": currency,
        "ok": True,
    }
"""


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            "-C",
            str(repo),
            *args,
        ],
        check=True,
        capture_output=True,
    )


def _make_repo(path: Path) -> None:
    """Thirty-six small files in three themes: enough for three topics."""
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    for theme, words in THEMES.items():
        for i in range(12):
            (path / f"{theme}_{i}.txt").write_text(
                f"{theme} module {i}. " + (words + " ") * 6 + f"number {i}\n"
            )
    (path / "billing_rules.py").write_text(RULES)
    _git(path, "add", ".")
    _git(path, "commit", "-q", "-m", "first")


@dataclass
class Server:
    home: Path
    db_path: Path
    repo: Path
    models: FakeModels

    def hrono(self, *args: str, stdin: str | None = None) -> str:
        result = CliRunner().invoke(
            cli.app,
            list(args),
            input=stdin,
            env={"HRONO_HOME": str(self.home)},
        )
        assert result.exit_code == 0, result.output
        return result.output

    def sync(self) -> dict[str, object]:
        """`hrono tree sync default`, followed to its end; the job's result."""
        said = self.hrono("tree", "sync", "default")
        job = next(w for w in said.split() if w.startswith("job_")).strip(
            ".,;:"
        )
        self.hrono("jobs", "watch", job)
        return json.loads(self.hrono("jobs", "get", job, "--json"))

    def edit(self, name: str, text: str) -> None:
        (self.repo / name).write_text(text)
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-q", "-m", f"edit {name}")

    def write(self, sql: str, *args: object) -> None:
        conn = connect(self.db_path)
        try:
            with conn:
                conn.execute(sql, args)
        finally:
            conn.close()

    def query(self, sql: str, *args: object) -> list[sqlite3.Row]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            return conn.execute(sql, args).fetchall()
        finally:
            conn.close()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def built(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[Server]:
    """A server over a tree built once from a thirty-six file repository."""
    root = tmp_path_factory.mktemp("sync-server")
    repo = root / "repo"
    _make_repo(repo)
    db_path = root / "hrono.db"
    port = _free_port()
    said = io.StringIO()
    with contextlib.redirect_stdout(said):  # what `hrono serve` does first
        cli._bootstrap(KEY, db_path, "127.0.0.1", port)
    token = next(
        line.split("token:")[1].strip()
        for line in said.getvalue().splitlines()
        if "token:" in line
    )
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(db_path=db_path, master_key=KEY),
            host="127.0.0.1",
            port=port,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    with fake_models() as (endpoint, models):
        live = Server(root / "home", db_path, repo, models)
        live.hrono(
            "profile",
            "add",
            "t",
            "--server",
            f"http://127.0.0.1:{port}",
            "--token",
            token,
        )
        live.hrono(
            "connections",
            "set",
            "fake",
            "-f",
            "-",
            stdin=json.dumps(
                {
                    "name": "fake",
                    "provider": "openai-compatible",
                    "endpoint": endpoint,
                    "auth": {"method": "none"},
                }
            ),
        )
        for name, kind, upstream, role in (
            ("emb", "embedding", EMBED, None),
            ("condense", "text", CONDENSE, "condense"),
            ("brief", "text", BRIEF, "brief"),
            ("upper", "text", UPPER, "brief-upper"),
            ("judge", "text", JUDGE, "judge"),
        ):
            live.hrono(
                "models",
                "set",
                name,
                "-f",
                "-",
                stdin=json.dumps(
                    {
                        "name": name,
                        "kind": kind,
                        "connection": "fake",
                        "model": upstream,
                        "role": role,
                        "params": {"dims": 24} if kind == "embedding" else {},
                        "price": None,
                    }
                ),
            )
        live.hrono(
            "sources",
            "set",
            "repo",
            "-f",
            "-",
            stdin=json.dumps(
                {
                    "name": "repo",
                    "type": "git",
                    "url": str(repo),
                    "auth": {"method": "none"},
                }
            ),
        )
        said = live.hrono("tree", "maintain", "default")
        job = next(w for w in said.split() if w.startswith("job_")).strip(
            ".,;:"
        )
        live.hrono("jobs", "watch", job)
        yield live
    server.should_exit = True
    thread.join(timeout=10)


def test_the_tree_was_built(built: Server) -> None:
    assert built.query("SELECT COUNT(*) AS n FROM briefs")[0]["n"] > 0


def _leaf_of(server: Server, path: str) -> sqlite3.Row:
    return server.query(
        "SELECT b.node_id, b.text, b.member_signature FROM briefs b "
        "JOIN node_members m ON m.node_id = b.node_id "
        "JOIN sections s ON s.id = m.section_id WHERE s.path = ?",
        path,
    )[0]


def test_a_changed_leaf_is_judged_and_re_briefed(built: Server) -> None:
    before = _leaf_of(built, "billing_0.txt")
    built.models.verdict = "major"
    built.models.reset()
    built.edit(
        "billing_0.txt", "billing module 0 now settles refunds by wire\n"
    )

    result = built.sync()

    after = _leaf_of(built, "billing_0.txt")
    assert result["result"]["tree"]["briefs_rewritten"] >= 1
    assert built.models.calls["judge"] >= 1
    assert built.models.calls["brief"] >= 1
    assert after["member_signature"] != before["member_signature"]
    assert after["text"] != before["text"]
    judged = built.query(
        "SELECT verdict FROM update_log WHERE node_id = ?", before["node_id"]
    )
    assert [row["verdict"] for row in judged] == ["major"]


def test_a_sync_that_changed_nothing_calls_no_model_three_times(
    built: Server,
) -> None:
    built.sync()  # whatever an earlier test left to settle
    built.models.reset()

    for _ in range(3):
        result = built.sync()["result"]

        assert result["changed"] is False
    assert built.models.total() == 0
    assert built.models.embedded == []


def test_an_unscoped_embed_pays_nothing_for_a_former_models_body(
    built: Server,
) -> None:
    orphan = "A body a former condense model wrote, which nothing reads."
    conn = sqlite3.connect(built.db_path)
    try:
        with conn:
            istore.upsert_content(
                conn, content_hash(orphan.encode()), orphan.encode()
            )
            conn.execute(
                "INSERT INTO condensations (content_hash, model_name, text, "
                "input_tokens, output_tokens, created_at) "
                "SELECT content_hash, 'former-condense-model', ?, 1, 1, 't' "
                "FROM sections LIMIT 1",
                (orphan,),
            )
    finally:
        conn.close()
    built.models.reset()

    built.sync()

    assert orphan not in built.models.embedded


def test_a_talk_back_brief_is_retried_once_then_left_alone(
    built: Server,
) -> None:
    built.sync()  # whatever an earlier test left to settle
    leaf = _leaf_of(built, "network_3.txt")["node_id"]
    # its members moved since it was written
    built.write(
        "UPDATE briefs SET member_signature = 'moved' WHERE node_id = ?", leaf
    )
    built.models.talk_back = True
    built.models.reset()

    try:
        for _ in range(3):
            built.sync()
    finally:
        built.models.talk_back = False

    assert built.models.calls["brief"] == 2  # the retry inside the one call
    flagged = built.query("SELECT flagged FROM briefs WHERE node_id = ?", leaf)[
        0
    ]["flagged"]
    assert flagged == "talks-to-the-caller"


def test_a_reformat_only_change_is_mechanical_with_no_judge_call(
    built: Server,
) -> None:
    built.sync()  # whatever an earlier test left to settle
    before = _leaf_of(built, "billing_rules.py")
    built.models.verdict = "major"  # what a judge asked here would say
    built.models.reset()
    built.edit("billing_rules.py", REFORMATTED)

    result = built.sync()["result"]

    after = _leaf_of(built, "billing_rules.py")
    assert result["mechanical"] == 1
    assert built.models.calls["judge"] == 0
    assert built.models.calls["brief"] == 0
    assert after["text"] == before["text"]  # the brief is kept
    assert after["member_signature"] != before["member_signature"]
    logged = built.query(
        "SELECT verdict, gate FROM update_log WHERE node_id = ? "
        "ORDER BY id DESC LIMIT 1",
        before["node_id"],
    )[0]
    assert (logged["verdict"], logged["gate"]) == ("mechanical", "ast-equal")
