"""Reach + auth validation for git sources, run on write via the hook seam.

Uses ``git ls-remote`` (no clone, no content read) with a bounded timeout. The
credential is never placed in a reason, log line, or stored row: outcomes are
reported as opaque "cannot reach" / "authentication failed" reasons only.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from hrono.registry.descriptor import ValidationFailed
from hrono.registry.validation.git_auth import git_auth

if TYPE_CHECKING:
    from hrono.registry.descriptor import ValidationContext

_TIMEOUT = 10.0
_AUTH_MARKERS = (
    "authentication failed",
    "could not read username",
    "invalid username or password",
    "403",
    "permission denied",
    "access denied",
)

_SCP = re.compile(r"^[^/@:]+@([^/:]+):")  # git@host:owner/repo
_QUOTED = re.compile(r"'[^'\s]*'")  # how git names a location: no prose

Runner = Callable[[str, dict[str, str], list[str], float], tuple[int, str]]


def validate_git(
    config: dict[str, object],
    context: ValidationContext | None = None,
    *,
    run: Runner | None = None,
    timeout: float = _TIMEOUT,
) -> None:
    """Reject the write unless the git repo is reachable and auth works.

    ``context`` is unused here — git sources need only their own config.
    """
    probe = run if run is not None else _run
    auth = config["auth"]
    url = str(config["url"])

    with git_auth(url, auth) as (effective, env, config_args):  # type: ignore[arg-type]
        code, stderr = probe(effective, env, config_args, timeout)

    if code == 0:
        return
    # git echoes the location back, quoted and sometimes reworded (a file://
    # url as its bare path), and a path or host such as "repo403" is not a
    # refusal: only what git says about it is read
    said = _QUOTED.sub("", stderr.replace(effective, "").replace(url, ""))
    said = said.lower()
    if host := _host(url):  # named bare when it cannot be resolved
        said = said.replace(host, "")
    if any(marker in said for marker in _AUTH_MARKERS):
        raise ValidationFailed("authentication failed")
    raise ValidationFailed("cannot reach repository")


def _host(url: str) -> str:
    """The host of an http(s), ssh or scp-like (``git@host:path``) url."""
    if scp := _SCP.match(url):
        return scp.group(1).lower()
    return (urlsplit(url).hostname or "").lower()


def _run(
    url: str, env: dict[str, str], config_args: list[str], timeout: float
) -> tuple[int, str]:
    try:
        completed = subprocess.run(
            ["git", *config_args, "ls-remote", "--", url],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    return completed.returncode, completed.stderr
