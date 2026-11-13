import pytest

from hrono.registry.descriptor import ValidationFailed
from hrono.registry.validation.git_validation import validate_git

TOKEN = "gh-token-donotleak"


def body(**auth: object) -> dict[str, object]:
    return {
        "name": "r",
        "type": "git",
        "url": "https://github.com/acme/repo",
        "auth": auth,
    }


def ok_runner(seen: list) -> object:
    def run(url: str, env: dict, config: list, t: float) -> tuple[int, str]:
        seen.append((url, env, config))
        return 0, ""

    return run


def test_none_auth_passes_when_reachable() -> None:
    validate_git(body(method="none"), run=lambda url, env, cfg, t: (0, ""))


def test_subprocess_env_excludes_the_master_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HRONO_MASTER_KEY", "crown-jewel-secret")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    seen: list = []
    validate_git(body(method="token", token=TOKEN), run=ok_runner(seen))
    _, env, _ = seen[0]
    # the crown-jewel secret is never handed to the git subprocess
    assert "HRONO_MASTER_KEY" not in env
    assert "crown-jewel-secret" not in env.values()
    # git still gets what it legitimately needs, and validation succeeded
    assert env["PATH"] == "/usr/bin:/bin"
    assert env["GIT_TERMINAL_PROMPT"] == "0"


def test_token_stays_out_of_the_url_and_goes_to_env() -> None:
    seen: list = []
    validate_git(body(method="token", token=TOKEN), run=ok_runner(seen))
    url, env, config = seen[0]
    assert TOKEN not in url
    assert url == "https://github.com/acme/repo"
    assert env["HRONO_GIT_TOKEN"] == TOKEN
    assert any("x-access-token" in arg for arg in config)
    assert all(TOKEN not in arg for arg in config)


def test_ssh_auth_sets_ssh_command_with_key() -> None:
    seen: list = []
    validate_git(
        body(method="ssh", key="PRIVATE-KEY-BODY"), run=ok_runner(seen)
    )
    _, env, _ = seen[0]
    assert "GIT_SSH_COMMAND" in env
    assert "-i " in env["GIT_SSH_COMMAND"]


def test_unreachable_is_rejected() -> None:
    def run(url: str, env: dict, cfg: list, t: float) -> tuple[int, str]:
        return 128, "fatal: unable to access: Could not resolve host"

    with pytest.raises(ValidationFailed) as caught:
        validate_git(body(method="none"), run=run)
    assert "reach" in str(caught.value)


def test_a_location_that_spells_an_auth_word_is_still_just_unreachable() -> (
    None
):
    # git names the path in its complaint; "403" in a directory name once made
    # the setup page say "authentication failed" for a path that is not there
    place = "/tmp/pytest-403b7h/nowhere"
    config = {**body(method="none"), "url": place}
    complaint = f"fatal: '{place}' does not appear to be a git repository"
    with pytest.raises(ValidationFailed, match="cannot reach repository"):
        validate_git(config, run=lambda url, env, cfg, t: (128, complaint))


def test_a_file_url_that_spells_an_auth_word_is_still_just_unreachable() -> (
    None
):
    # git names a file:// location by its bare path, so the url as typed is
    # not in the complaint; what git quotes is the location, never a refusal
    config = {**body(method="none"), "url": "file:///srv/repo-403"}
    complaint = (
        "fatal: '/srv/repo-403' does not appear to be a git repository\n"
        "fatal: Could not read from remote repository."
    )
    with pytest.raises(ValidationFailed, match="cannot reach repository"):
        validate_git(config, run=lambda url, env, cfg, t: (128, complaint))


@pytest.mark.parametrize(
    ("url", "complaint"),
    [
        (
            "https://Host-403.invalid/r.git",
            "fatal: unable to access 'https://Host-403.invalid/r.git/': "
            "Could not resolve host: Host-403.invalid",
        ),
        (
            "git@host-403.invalid:acme/r.git",
            "ssh: Could not resolve hostname host-403.invalid: "
            "nodename nor servname provided, or not known\n"
            "fatal: Could not read from remote repository.",
        ),
    ],
)
def test_a_host_that_spells_an_auth_word_is_still_just_unreachable(
    url: str, complaint: str
) -> None:
    # git names the host bare, outside the quotes, when it cannot resolve it
    config = {**body(method="none"), "url": url}
    with pytest.raises(ValidationFailed, match="cannot reach repository"):
        validate_git(config, run=lambda url, env, cfg, t: (128, complaint))


def test_a_refusal_naming_its_location_is_still_an_auth_failure() -> None:
    complaint = (
        "remote: Permission to acme/repo.git denied.\n"
        "fatal: unable to access 'https://github.com/acme/repo/': "
        "The requested URL returned error: 403"
    )
    with pytest.raises(ValidationFailed, match="authentication failed"):
        validate_git(
            body(method="none"), run=lambda url, env, cfg, t: (128, complaint)
        )


def test_prose_between_two_apostrophes_is_still_read() -> None:
    complaint = "remote: you don't have rights: permission denied, isn't it"
    with pytest.raises(ValidationFailed, match="authentication failed"):
        validate_git(
            body(method="none"), run=lambda url, env, cfg, t: (128, complaint)
        )


def test_bad_auth_is_rejected() -> None:
    def run(url: str, env: dict, cfg: list, t: float) -> tuple[int, str]:
        return (
            128,
            "remote: Invalid username or password.\nAuthentication failed",
        )

    with pytest.raises(ValidationFailed) as caught:
        validate_git(body(method="token", token=TOKEN), run=run)
    assert "auth" in str(caught.value).lower()


def test_token_never_appears_in_the_rejection_reason() -> None:
    def run(url: str, env: dict, cfg: list, t: float) -> tuple[int, str]:
        return 128, f"fatal: could not read from {url}"

    with pytest.raises(ValidationFailed) as caught:
        validate_git(body(method="token", token=TOKEN), run=run)
    assert TOKEN not in str(caught.value)


def test_timeout_is_treated_as_unreachable() -> None:
    with pytest.raises(ValidationFailed) as caught:
        validate_git(
            body(method="none"), run=lambda u, e, c, t: (124, "timed out")
        )
    assert "reach" in str(caught.value)
