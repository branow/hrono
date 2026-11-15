import pytest
from typer.testing import CliRunner

from hrono import cli
from hrono.client.http import NoProfile, RequestFailed

runner = CliRunner()


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def post(self, path: str, body: dict) -> object:
        self.calls.append((path, body))
        return {"job_id": "job_abc"}


def test_maintain_posts_and_prints_the_job_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeClient()
    monkeypatch.setattr("hrono.tree.commands.from_profile", lambda: fake)
    result = runner.invoke(cli.app, ["tree", "maintain", "acme"])
    assert result.exit_code == 0
    assert fake.calls == [("/trees/acme/maintain", {})]
    assert "job_abc" in result.output


def test_no_profile_is_a_clean_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_no_profile() -> object:
        raise NoProfile

    monkeypatch.setattr("hrono.tree.commands.from_profile", raise_no_profile)
    result = runner.invoke(cli.app, ["tree", "maintain", "acme"])
    assert result.exit_code == 1
    assert "profile" in result.output.lower()


class FakePoolClient:
    def __init__(self, pool: list[dict[str, object]]) -> None:
        self.pool = pool
        self.calls: list[str] = []

    def get(self, path: str) -> object:
        self.calls.append(path)
        return {"count": len(self.pool), "pending": self.pool}


def test_pending_lists_the_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakePoolClient(
        [{"content_hash": "ab", "path": "docs/stranded.md", "batch": 4}]
    )
    monkeypatch.setattr("hrono.tree.commands.from_profile", lambda: fake)
    result = runner.invoke(cli.app, ["tree", "pending", "acme"])
    assert result.exit_code == 0
    assert fake.calls == ["/trees/acme/pending"]
    assert "docs/stranded.md" in result.output
    assert "1 pending section in tree 'acme'." in result.output


def test_pending_pluralises_a_bigger_pool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakePoolClient(
        [
            {"content_hash": "ab", "path": "a.md", "batch": 4},
            {"content_hash": "cd", "path": "b.md", "batch": 5},
        ]
    )
    monkeypatch.setattr("hrono.tree.commands.from_profile", lambda: fake)
    result = runner.invoke(cli.app, ["tree", "pending", "acme"])
    assert result.exit_code == 0
    assert "2 pending sections in tree 'acme'." in result.output


class FakeEstimateClient:
    def __init__(self, body: dict[str, object]) -> None:
        self.body = body
        self.calls: list[str] = []

    def get(self, path: str) -> object:
        self.calls.append(path)
        return self.body


ESTIMATE = {
    "kind": "build",
    "sections": 100,
    "calls": 40,
    "tokens": {"input": 1_000_000, "output": 50_000},
    "seconds": 300,
    "metered": None,
    "subscription": {"usd": 5.0, "low": 4.5, "high": 5.5},
    "unpriced": [],
    "basis": "100 sections counted from 9 files",
    "unread": ["docs"],
    "elsewhere": [],
}


def test_estimate_prints_the_range_and_what_was_left_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeEstimateClient(ESTIMATE)
    monkeypatch.setattr("hrono.tree.commands.from_profile", lambda: fake)

    result = runner.invoke(cli.app, ["tree", "estimate", "acme"])

    assert result.exit_code == 0
    assert fake.calls == ["/trees/acme/estimate"]
    assert "about 40 model calls over 100 sections" in result.output
    assert "$4.50 to $5.50" in result.output
    assert "estimate and not spend" in result.output
    assert "not fetched yet: docs" in result.output


def test_estimate_money_reads_as_every_other_page_prints_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cheap = {**ESTIMATE, "metered": {"low": 0.0, "high": 0.003}}
    cheap["subscription"] = {"low": 0.001, "high": 0.002}
    fake = FakeEstimateClient(cheap)
    monkeypatch.setattr("hrono.tree.commands.from_profile", lambda: fake)

    result = runner.invoke(cli.app, ["tree", "estimate", "acme"])

    assert "Billed: $0.00 to <$0.01." in result.output
    assert "not spend: <$0.01." in result.output
    assert "0.003" not in result.output


def test_estimate_of_a_sync_asks_for_the_sections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeEstimateClient({**ESTIMATE, "kind": "sync"})
    monkeypatch.setattr("hrono.tree.commands.from_profile", lambda: fake)

    result = runner.invoke(
        cli.app, ["tree", "estimate", "acme", "--sections", "40"]
    )

    assert fake.calls == ["/trees/acme/estimate?sections=40"]
    assert "Syncing 'acme'" in result.output


def test_a_price_whose_low_end_is_under_a_cent_reads_up_to_the_high_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    money = {"low": 0.002, "high": 19.07, "usd": 1.0}
    body = {**ESTIMATE, "kind": "sync", "metered": money, "subscription": None}
    fake = FakeEstimateClient(body)
    monkeypatch.setattr("hrono.tree.commands.from_profile", lambda: fake)

    result = runner.invoke(
        cli.app, ["tree", "estimate", "acme", "--sections", "10"]
    )

    assert "Billed: up to $19.07." in result.output
    assert "<$0.01 to" not in result.output


@pytest.mark.parametrize(
    ("sections", "calls", "line"),
    [
        (1, 18, "about 18 model calls over 1 section, "),
        (0, 0, "Syncing 'acme': no model call."),
    ],
)
def test_estimate_says_one_section_and_no_model_call(
    monkeypatch: pytest.MonkeyPatch, sections: int, calls: int, line: str
) -> None:
    money = {"low": 0.0, "high": 0.0, "usd": 0.0}
    body = {
        **ESTIMATE,
        "kind": "sync",
        "sections": sections,
        "calls": calls,
        "subscription": money,
    }
    monkeypatch.setattr(
        "hrono.tree.commands.from_profile", lambda: FakeEstimateClient(body)
    )

    result = runner.invoke(
        cli.app, ["tree", "estimate", "acme", "--sections", str(sections)]
    )

    assert line in result.output
    assert "1 sections" not in result.output
    assert "0 model calls" not in result.output


def test_estimate_of_a_built_tree_names_the_cli_option(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Refusing:
        def get(self, path: str) -> object:
            raise RequestFailed(
                400,
                "tree acme is built: say how many new sections to place, as "
                "?sections=N",
                "sections-needed",
            )

    monkeypatch.setattr("hrono.tree.commands.from_profile", lambda: Refusing())

    result = runner.invoke(cli.app, ["tree", "estimate", "acme"])

    assert result.exit_code != 0
    assert "--sections N" in result.output
    assert "?sections=N" not in result.output


def test_estimate_says_when_nothing_could_be_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = {"unread": ["docs"], "elsewhere": ["wiki"]}
    monkeypatch.setattr(
        "hrono.tree.commands.from_profile", lambda: FakeEstimateClient(body)
    )

    result = runner.invoke(cli.app, ["tree", "estimate", "acme"])

    assert result.exit_code == 0
    assert "Nothing to estimate for tree 'acme' yet." in result.output
    assert "only git sources can be sized here: wiki" in result.output
