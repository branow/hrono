"""The CLI is a thin client — commands exist and address the server."""

import json
from pathlib import Path
from unittest import mock

import pytest
from typer.testing import CliRunner

from hrono.cli import _bootstrap_message, app

runner = CliRunner()


class FakeClient:
    """Records the requests a command makes, so the wiring is observable."""

    def __init__(self, reply: object = None) -> None:
        self.reply = reply if reply is not None else {}
        self.calls: list[tuple[str, str, object]] = []

    def get(self, path: str) -> object:
        self.calls.append(("GET", path, None))
        return self.reply

    def post(self, path: str, body: dict[str, object]) -> object:
        self.calls.append(("POST", path, body))
        return self.reply

    def put(
        self, path: str, body: dict[str, object], **options: object
    ) -> object:
        self.calls.append(("PUT", path, body))
        self.options = options
        return self.reply

    def delete(self, path: str) -> object:
        self.calls.append(("DELETE", path, None))
        return self.reply


def _patch(monkeypatch: pytest.MonkeyPatch, module: str, client: FakeClient):
    monkeypatch.setattr(f"{module}.from_profile", lambda: client)
    return client


def test_tree_sync_posts_the_operator_verb(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _patch(
        monkeypatch, "hrono.tree.commands", FakeClient({"job_id": "j1"})
    )

    result = runner.invoke(app, ["tree", "sync", "default"])

    assert result.exit_code == 0
    assert client.calls == [("POST", "/trees/default/sync", {})]
    assert "hrono jobs watch j1" in result.stdout


@pytest.mark.parametrize(
    "collection", ["sources", "connections", "models", "prompts"]
)
def test_each_collection_has_the_four_config_commands(
    collection: str,
) -> None:
    # registering a source must not need hand-written curl.
    listing = runner.invoke(app, [collection, "--help"]).stdout

    for command in ("list", "get", "set", "rm"):
        assert command in listing


def test_set_puts_the_config_so_it_creates_or_replaces(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = _patch(monkeypatch, "hrono.registry.commands", FakeClient())
    config = tmp_path / "s.json"
    config.write_text(json.dumps({"name": "repo", "type": "git"}))

    result = runner.invoke(app, ["sources", "set", "repo", "-f", str(config)])

    assert result.exit_code == 0
    method, path, body = client.calls[0]
    assert (method, path) == ("PUT", "/sources/repo")
    assert body == {"name": "repo", "type": "git"}


def test_set_reads_stdin_for_a_dash_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # the README Quickstart pipes a heredoc through `-f -`
    client = _patch(monkeypatch, "hrono.registry.commands", FakeClient())

    result = runner.invoke(
        app,
        ["sources", "set", "repo", "-f", "-"],
        input=json.dumps({"name": "repo", "type": "git"}),
    )

    assert result.exit_code == 0, result.output
    assert client.calls[0][2] == {"name": "repo", "type": "git"}


def test_set_defaults_the_name_from_the_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = _patch(monkeypatch, "hrono.registry.commands", FakeClient())
    config = tmp_path / "s.json"
    config.write_text(json.dumps({"type": "git"}))

    runner.invoke(app, ["sources", "set", "repo", "-f", str(config)])

    assert client.calls[0][2]["name"] == "repo"


def test_set_gives_the_write_the_budget_its_validation_needs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # validating a local model loads its weights, which outlasts the client's
    # 10s read default — the write would land and report a timeout.
    from hrono.registry.commands import WRITE_TIMEOUT

    client = _patch(monkeypatch, "hrono.registry.commands", FakeClient())
    config = tmp_path / "m.json"
    config.write_text(json.dumps({"kind": "embedding"}))

    runner.invoke(app, ["models", "set", "emb", "-f", str(config)])

    assert WRITE_TIMEOUT > 10.0
    assert client.options == {
        "timeout": WRITE_TIMEOUT,
        "check": "hrono models get emb",
    }


def test_a_timed_out_set_names_the_command_that_shows_if_it_landed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # through the real client and the one boundary — a write that timed
    # out may have landed, so the reader is told what to run, not to retry.
    import httpx

    from hrono.client.http import Client

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    http = httpx.Client(
        transport=httpx.MockTransport(slow), base_url="http://server"
    )
    real = Client("http://server", "t", http=http)
    monkeypatch.setattr("hrono.registry.commands.from_profile", lambda: real)
    config = tmp_path / "m.json"
    config.write_text(json.dumps({"kind": "embedding"}))

    result = runner.invoke(app, ["models", "set", "emb", "-f", str(config)])

    assert result.exit_code == 3  # transport trouble, distinguishable by code
    assert "within 120s" in result.stderr
    assert "check with 'hrono models get emb'" in result.stderr
    assert "Wrote" not in result.stdout


def test_a_config_that_is_not_json_fails_cleanly(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch(monkeypatch, "hrono.registry.commands", FakeClient())
    config = tmp_path / "s.json"
    config.write_text("{not json")

    result = runner.invoke(app, ["sources", "set", "repo", "-f", str(config)])

    assert result.exit_code == 1
    assert "not valid JSON" in result.stderr  # a clean line, not a traceback
    assert "Traceback" not in result.stderr


def test_jobs_get_renders_what_the_run_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # one verb over six stages is only acceptable if the operator can find out
    # what happened.
    client = _patch(
        monkeypatch,
        "hrono.jobs.commands",
        FakeClient(
            {
                "id": "j1",
                "op": "sync-tree",
                "status": "succeeded",
                "error": None,
                "result": {"judged": 3, "abstained": 1, "incomplete": True},
            }
        ),
    )

    result = runner.invoke(app, ["jobs", "get", "j1"])

    assert result.exit_code == 0
    assert client.calls == [("GET", "/jobs/j1", None)]
    assert "abstained" in result.stdout
    assert "true" in result.stdout.lower()


def test_jobs_get_says_so_when_nothing_was_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch(
        monkeypatch,
        "hrono.jobs.commands",
        FakeClient(
            {
                "id": "j2",
                "op": "embed",
                "status": "succeeded",
                "error": None,
                "result": None,
            }
        ),
    )

    result = runner.invoke(app, ["jobs", "get", "j2"])

    assert "none reported" in result.stdout


def test_the_bootstrap_hint_addresses_the_server_that_was_started() -> None:
    # served with --port 8299 it printed http://127.0.0.1:8080 — the one
    # copy-pasteable line in hrono's first run pointed at nothing.
    message = _bootstrap_message("tok", "0.0.0.0", 8299)

    assert "http://0.0.0.0:8299" in message
    assert "8080" not in message


def test_there_is_no_command_that_runs_a_single_stage() -> None:
    # the service door is HTTP and admin-only, deliberately. A debugging
    # tool that looks like a product feature invites users to build workflows
    # on stages that are only safe in one order. Stages must run in one
    # order, and a wrong order produces a map that looks right and is quietly
    # wrong.
    top = runner.invoke(app, ["--help"]).stdout
    jobs = runner.invoke(app, ["jobs", "--help"]).stdout
    tree = runner.invoke(app, ["tree", "--help"]).stdout

    assert "run" not in jobs.split("Commands")[-1]
    for stage in ("propagate", "repair", "settle", "monitor"):
        assert stage not in top
    for stage in ("propagate", "repair", "monitor", "settle", "update"):
        assert stage not in tree


def test_rm_says_whether_the_config_is_gone_or_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # a seeded default is RESET rather than removed, and which happened is a
    # different thing for a user to know.
    deleted = _patch(
        monkeypatch, "hrono.registry.commands", FakeClient({"deleted": "x"})
    )
    gone = runner.invoke(app, ["prompts", "rm", "x", "--force"]).stdout
    assert deleted.calls == [("DELETE", "/prompts/x", None)]
    assert "Deleted" in gone

    _patch(
        monkeypatch, "hrono.registry.commands", FakeClient({"reset": "brief"})
    )
    reset = runner.invoke(app, ["prompts", "rm", "brief", "--force"]).stdout
    assert "Reset" in reset


def test_one_boundary_renders_every_cli_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # presentation is not each command's business — commands raise, the
    # boundary renders, and a command body carries no error handling at all,
    # so per-command `_run` helpers cannot drift apart.
    from hrono.client.http import ClientError

    def boom() -> object:
        raise ClientError(401, {"error": {"message": "bad token"}})

    monkeypatch.setattr(
        "hrono.tree.commands.from_profile", lambda: _Raiser(boom)
    )

    result = runner.invoke(app, ["tree", "sync", "default"])

    assert result.exit_code == 1
    assert "Traceback" not in result.stderr
    assert result.stderr.strip()  # a line, not silence


class _Raiser:
    def __init__(self, fn: object) -> None:
        self.fn = fn

    def __getattr__(self, name: str) -> object:
        def call(*_args: object, **_kw: object) -> object:
            return self.fn()  # type: ignore[operator]

        return call


def test_a_command_body_has_no_error_handling() -> None:
    # the criterion that makes this stick: adding a command must require no new
    # error-handling boilerplate, so there must be none to copy.
    import inspect

    from hrono.jobs import commands as jobs_cmds
    from hrono.registry import commands as reg_cmds
    from hrono.tree import commands as tree_cmds

    for module in (tree_cmds, jobs_cmds, reg_cmds):
        source = inspect.getsource(module)
        assert "except ClientError" not in source
        assert "def _run(" not in source


def test_a_more_specific_renderer_wins_over_its_base() -> None:
    # the boundary's lookup is first-match by isinstance, so ORDER decides when
    # one entry subclasses another. No two entries are related today, so this
    # pins the RULE rather than a current behaviour — the next person to add a
    # subclass entry gets a failing test instead of a silent wrong message.
    from hrono.cli_boundary import RENDERERS, render

    class Base(Exception):
        pass

    class Specific(Base):
        pass

    ordered = {Specific: lambda _e: "specific", Base: lambda _e: "base"}
    with mock.patch.dict(RENDERERS, ordered, clear=True):
        assert render(Specific()) == "specific"
        assert render(Base()) == "base"


def test_an_error_the_table_does_not_know_is_not_rendered() -> None:
    # a boundary that renders everything would swallow real bugs into a
    # one-line message; anything unmapped must escape as itself.
    from hrono.cli_boundary import render

    assert render(RuntimeError("a genuine bug")) is None


def test_export_keeps_levels_and_reports_the_shape(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    shape = {
        "levels": 3,
        "pages_per_level": [1, 2, 120],
        "widest_page": 61,
        "widest_node": 7,
        "width_budget": 40,
        "within_budget": False,
    }
    client = _patch(
        monkeypatch,
        "hrono.tree.commands",
        FakeClient(
            {"files": [{"path": "root.md", "content": "x"}], "shape": shape}
        ),
    )

    result = runner.invoke(
        app, ["tree", "export", "t", "-o", str(tmp_path), "--levels", "3"]
    )

    assert result.exit_code == 0
    assert client.calls == [("GET", "/trees/t/export?levels=3", None)]
    assert "pages per level 1 / 2 / 120" in result.stdout
    assert "widest page lists 61 entries" in result.stdout
    assert "over the 40-entry budget" in result.stdout


class LooseClient(FakeClient):
    """FakeClient that tolerates per-call options (timeout, check)."""

    def get(self, path: str, **options: object) -> object:
        self.calls.append(("GET", path, None))
        return self.reply

    def post(
        self, path: str, body: dict[str, object], **options: object
    ) -> object:
        self.calls.append(("POST", path, body))
        return self.reply


def test_recall_with_one_argument_uses_the_profile_default_tree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # --default-tree was stored and never read anywhere (a flag that lied);
    # now `hrono recall "question"` answers from it.
    monkeypatch.setenv("HRONO_HOME", str(tmp_path))
    runner.invoke(
        app,
        [
            "profile",
            "add",
            "p",
            "--server",
            "http://s",
            "--token",
            "t",
            "--default-tree",
            "beta",
        ],
    )
    client = _patch(
        monkeypatch, "hrono.cli", LooseClient({"hits": [], "message": "none"})
    )

    result = runner.invoke(app, ["recall", "what is auth"])

    assert result.exit_code == 0
    assert client.calls[0][1] == "/trees/beta/recall"
    assert client.calls[0][2]["question"] == "what is auth"


def test_recall_with_two_arguments_names_the_tree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _patch(
        monkeypatch, "hrono.cli", LooseClient({"hits": [], "message": "none"})
    )

    result = runner.invoke(app, ["recall", "alpha", "what is auth"])

    assert result.exit_code == 0
    assert client.calls[0][1] == "/trees/alpha/recall"


def test_profile_set_token_replaces_only_the_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # recovery's missing verb: after `admin reset-token`, `profile add` fails
    # on the profile that already exists, and nothing else recorded the new
    # token.
    from hrono.profile.store import Store, config_path

    monkeypatch.setenv("HRONO_HOME", str(tmp_path))
    runner.invoke(
        app,
        ["profile", "add", "p", "--server", "http://s", "--token", "old"],
    )

    result = runner.invoke(app, ["profile", "set-token", "p", "--token", "new"])

    assert result.exit_code == 0
    active = Store(config_path()).current()
    assert active is not None
    assert (active.token, active.server_url) == ("new", "http://s")


def test_exit_codes_tell_transport_auth_and_missing_apart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # scripts gate on these; one code for every failure made "server down",
    # "wrong token" and "no such tree" indistinguishable.
    from hrono.client.http import NotFound, Unauthorized, Unreachable

    class Raiser:
        def __init__(self, error: Exception) -> None:
            self._error = error

        def post(self, path: str, body: object, **options: object) -> object:
            raise self._error

    cases = [
        (Unreachable("http://s"), 3),
        (Unauthorized("bad token"), 4),
        (NotFound("tree not registered: ghost"), 5),
    ]
    for error, expected in cases:
        monkeypatch.setattr(
            "hrono.tree.commands.from_profile", lambda e=error: Raiser(e)
        )
        result = runner.invoke(app, ["tree", "sync", "ghost"])
        assert result.exit_code == expected, (error, result.exit_code)
    # and the server's own sentence survives to stderr for the 404
    assert "tree not registered: ghost" in result.stderr


def test_jobs_get_exits_nonzero_for_a_failed_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `jobs get` exited 0 whatever the status, so nothing could gate on it.
    client = _patch(
        monkeypatch,
        "hrono.jobs.commands",
        FakeClient({"id": "j1", "op": "sync-tree", "status": "failed"}),
    )

    result = runner.invoke(app, ["jobs", "get", "j1"])

    assert client.calls == [("GET", "/jobs/j1", None)]
    assert result.exit_code == 1


def test_tree_sync_with_no_job_id_fails_instead_of_printing_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch(monkeypatch, "hrono.tree.commands", FakeClient({}))

    result = runner.invoke(app, ["tree", "sync", "default"])

    assert result.exit_code == 1
    assert "None" not in result.stdout


def test_registry_rm_without_force_asks_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # one mistyped name must not delete a connection with its secret,
    # silently.
    client = _patch(monkeypatch, "hrono.registry.commands", FakeClient())

    refused = runner.invoke(app, ["connections", "rm", "prod"], input="n\n")
    agreed = runner.invoke(app, ["connections", "rm", "prod"], input="y\n")

    assert refused.exit_code == 1
    assert agreed.exit_code == 0
    assert client.calls == [  # each asks the server what it would do first
        ("DELETE", "/connections/prod?dry_run=true", None),
        ("DELETE", "/connections/prod?dry_run=true", None),
        ("DELETE", "/connections/prod", None),
    ]


def test_rm_says_what_it_will_delete_before_the_yes_and_what_went_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    note = "tree smoke: 3 topics, 3 briefs, 4 runs of history"
    client = _patch(
        monkeypatch,
        "hrono.registry.commands",
        FakeClient({"deleted": "smoke", "note": note}),
    )

    result = runner.invoke(app, ["tree", "config", "rm", "smoke"], input="y\n")

    before_yes = result.stdout.split("Delete trees/smoke?")[0]
    assert f"Deletes {note}." in before_yes
    assert f"Removed {note}." in result.stdout.split("Deleted")[-1]
    assert "EVERY" not in result.stdout
    assert client.calls[0] == ("DELETE", "/trees/smoke?dry_run=true", None)


def test_tree_config_rename_posts_and_names_what_it_leaves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _patch(
        monkeypatch,
        "hrono.tree.commands",
        FakeClient(
            {
                "renamed": "smoke",
                "to": "trial",
                "outside": ["agent.json", "exports"],
            }
        ),
    )

    result = runner.invoke(app, ["tree", "config", "rename", "smoke", "trial"])

    assert result.exit_code == 0
    assert client.calls == [("POST", "/trees/smoke/rename", {"name": "trial"})]
    assert "Renamed smoke to trial." in result.stdout
    # the settings file is read on THIS machine, never taken from the server
    assert "Still named smoke outside the server: exports." in result.stdout


def test_rename_names_this_homes_settings_file_only_when_it_holds_the_tree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HRONO_HOME", str(tmp_path))
    reply = {"renamed": "smoke", "to": "trial", "outside": ["exports"]}
    _patch(monkeypatch, "hrono.tree.commands", FakeClient(reply))

    bare = runner.invoke(app, ["tree", "config", "rename", "smoke", "trial"])
    (tmp_path / "agent.json").write_text(
        json.dumps({"projects": {"/p": {"tree": "smoke"}}})
    )
    named = runner.invoke(app, ["tree", "config", "rename", "smoke", "trial"])

    assert "agent.json" not in bare.stdout
    assert f"project entries in {tmp_path / 'agent.json'}; exports." in (
        named.stdout
    )


def test_tree_config_rename_names_a_default_tree_holding_the_old_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from hrono.profile.store import Profile, Store, config_path

    monkeypatch.setenv("HRONO_HOME", str(tmp_path))
    Store(config_path()).add(Profile("lab", "http://x", "t", "smoke"))
    _patch(
        monkeypatch,
        "hrono.tree.commands",
        FakeClient({"renamed": "smoke", "to": "trial", "outside": ["x"]}),
    )

    result = runner.invoke(app, ["tree", "config", "rename", "smoke", "trial"])
    other = runner.invoke(app, ["tree", "config", "rename", "elsewhere", "t2"])

    assert "Profile 'lab' still has default_tree smoke" in result.stdout
    assert "change it to trial" in result.stdout
    assert "default_tree" not in other.stdout


def test_a_dry_run_set_writes_nothing_and_says_the_insights_passes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    said = {
        "affected_trees": [],
        "insights": {
            "on": True,
            "threshold": 60000,
            "passes": [
                {"topic": 17, "name": "Flask docs", "level": 1, "characters": 9}
            ],
            "count": 1,
            "estimated_cost": {"usd": 2.82, "basis": "measured on Opus"},
            "note": "no model has the role insights",
        },
    }
    client = _patch(monkeypatch, "hrono.registry.commands", FakeClient(said))
    config = tmp_path / "t.json"
    config.write_text(json.dumps({"name": "flask", "sources": ["flask"]}))

    result = runner.invoke(
        app, ["tree", "config", "set", "flask", "-f", str(config), "--dry-run"]
    )

    assert result.exit_code == 0
    assert [c[1] for c in client.calls] == ["/trees/flask?dry_run=true"]
    assert "Nothing was written." in result.stdout
    assert "1 pass(es)" in result.stdout and "$2.82" in result.stdout
    assert "topic 17 'Flask docs', level 1" in result.stdout
    assert "No model has the role insights" in result.stdout


class Reviews(FakeClient):
    """A server whose tree has insights on and a model with the role."""

    def __init__(self, reply: object = None, insights: bool = True) -> None:
        super().__init__(reply)
        self.insights = insights

    def get(self, path: str) -> object:
        super().get(path)
        if path == "/models":
            return [{"name": "opus", "role": "insights"}]
        if path.startswith("/trees/"):
            return {"name": "flask", "insights": self.insights}
        return self.reply


def test_tree_review_queues_settle_follows_it_and_prints_the_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = {"insights": {"reviews": 2, "extends": 1, "findings": 5}}
    client = _patch(
        monkeypatch,
        "hrono.tree.commands",
        Reviews({"job_id": "j1", "result": result}),
    )
    monkeypatch.setattr("hrono.tree.commands.watch_job", lambda job_id: None)

    run = runner.invoke(app, ["tree", "review", "flask"])

    assert run.exit_code == 0
    assert client.calls[2] == (
        "POST",
        "/jobs",
        {"op": "settle", "tree": "flask", "scope": {"review_only": True}},
    )
    assert client.calls[3][:2] == ("GET", "/jobs/j1")
    assert "Reviewed 2 topics, extended 1: 5 findings." in run.stdout


def test_tree_review_with_nothing_due_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch(
        monkeypatch,
        "hrono.tree.commands",
        Reviews({"job_id": "j1", "result": {"settled": False}}),
    )
    monkeypatch.setattr("hrono.tree.commands.watch_job", lambda job_id: None)

    run = runner.invoke(app, ["tree", "review", "flask"])

    assert run.exit_code == 0
    assert "Nothing is due for review; no model was called." in run.stdout


def test_a_watched_job_that_failed_says_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # the event stream's last frame carries the status, not the error; a
    # `tree review` whose model answered 500 printed "failed" and nothing else
    class Streams(FakeClient):
        def stream(self, path: str):
            yield "event: state"
            yield 'data: {"id": "j1", "status": "failed"}'

    error = {"code": "llm-error", "message": "the model server returned 500"}
    _patch(
        monkeypatch,
        "hrono.jobs.commands",
        Streams({"id": "j1", "status": "failed", "error": error}),
    )

    run = runner.invoke(app, ["jobs", "watch", "j1"])

    assert run.exit_code == 1
    assert "llm-error: the model server returned 500" in run.output


def test_a_watched_job_that_failed_on_an_item_names_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Streams(FakeClient):
        def stream(self, path: str):
            yield 'data: {"id": "j1", "status": "failed"}'

    error = {
        "code": "llm-error",
        "message": "the model server returned 500",
        "details": {"stage": "review", "item": "review of topic 17"},
    }
    _patch(
        monkeypatch,
        "hrono.jobs.commands",
        Streams({"id": "j1", "status": "failed", "error": error}),
    )

    run = runner.invoke(app, ["jobs", "watch", "j1"])

    assert "returned 500 (on review of topic 17)" in run.output


def test_tree_review_on_a_drifted_tree_says_it_reclustered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # settle re-clusters and rewrites briefs first when the tree has drifted:
    # that calls the brief models, so "no model was called" would be false
    _patch(
        monkeypatch,
        "hrono.tree.commands",
        Reviews({"job_id": "j1", "result": {"settled": True}}),
    )
    monkeypatch.setattr("hrono.tree.commands.watch_job", lambda job_id: None)

    run = runner.invoke(app, ["tree", "review", "flask"])

    assert run.exit_code == 0
    assert "no model was called" not in run.stdout
    assert "re-clustered" in run.stdout


def test_tree_review_with_insights_off_says_so_and_queues_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _patch(
        monkeypatch, "hrono.tree.commands", Reviews({}, insights=False)
    )

    run = runner.invoke(app, ["tree", "review", "requests"])

    assert run.exit_code == 1
    assert "Insights is off for tree 'requests'" in run.stdout
    assert not [c for c in client.calls if c[0] == "POST"]


def test_a_watched_job_says_what_it_left_for_the_next_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `succeeded` alone reads the same for a run that finished everything and
    # one that left a call's item behind; the counted lines are where they
    # differ
    class Streams(FakeClient):
        def stream(self, path: str):
            yield 'data: {"id": "j1", "status": "succeeded"}'

    job = {
        "id": "j1",
        "op": "condense",
        "status": "succeeded",
        "result": {"condensed": 7, "left": 1},
    }
    _patch(monkeypatch, "hrono.jobs.commands", Streams(job))

    run = runner.invoke(app, ["jobs", "watch", "j1"])

    assert run.exit_code == 0
    assert "7 sections condensed" in run.stdout
    assert (
        "1 section left for the next run, its call did not finish" in run.stdout
    )


def test_job_get_says_what_it_left_for_the_next_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job = {
        "id": "j1",
        "op": "brief",
        "status": "succeeded",
        "result": {"briefed": 3, "topics_left": 2},
    }
    _patch(monkeypatch, "hrono.jobs.commands", FakeClient(job))

    run = runner.invoke(app, ["jobs", "get", "j1"])

    assert run.exit_code == 0
    assert "3 briefs written" in run.stdout
    assert "2 topics left for the next run" in run.stdout


def test_a_watched_sync_says_what_its_stages_left_for_the_next_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # a sync's own counts are the tree's (`briefs_rewritten`); a topic its
    # brief stage left is only in that stage's result, as the run page's
    # Stages card shows it (served drive: "9 briefs written" and nothing more)
    class Streams(FakeClient):
        def stream(self, path: str):
            yield 'data: {"id": "j1", "status": "succeeded"}'

    job = {
        "id": "j1",
        "op": "sync-tree",
        "status": "succeeded",
        "result": {
            "tree": {"briefs_rewritten": 8},
            "stages": [
                {"op": "update", "result": {"changed": False}},
                {"op": "brief", "result": {"briefed": 8, "topics_left": 1}},
            ],
        },
    }
    _patch(monkeypatch, "hrono.jobs.commands", Streams(job))

    run = runner.invoke(app, ["jobs", "watch", "j1"])

    assert run.exit_code == 0
    assert (
        "1 topic left for the next run, its call did not finish" in run.stdout
    )
    assert "update:" not in run.stdout  # a stage that did nothing says nothing
