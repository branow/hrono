"""The app never runs on the connection a test writes on (E081).

``tests/app_connection.py`` gives ``create_app(connection=conn)`` a second
connection to the same file. These two fail if that wiring goes: a new test
that writes on ``conn`` while the app's worker polls is then back on one sqlite3
handle with it, the pattern behind two hung suite runs.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from hrono.crypto.masterkey import reconcile
from hrono.db.database import open_database
from hrono.server.app import create_app
from tests.app_connection import of

KEY = Fernet.generate_key()


def _app_connection(tmp_path: Path) -> tuple[object, object]:
    conn = open_database(tmp_path / "hrono.db")
    reconcile(conn, KEY)
    app = create_app(connection=conn, master_key=KEY, key_id=1)
    with TestClient(app), app.state.db.connect() as active:
        return conn, active
    raise AssertionError("unreachable")


def test_the_app_runs_on_a_connection_of_its_own(tmp_path: Path) -> None:
    conn, active = _app_connection(tmp_path)

    assert active is not conn
    assert active is of(conn)  # type: ignore[arg-type]


@pytest.mark.adopts_raw_connection
def test_a_marked_test_lets_the_app_adopt_the_connection(
    tmp_path: Path,
) -> None:
    conn, active = _app_connection(tmp_path)

    assert active is conn
