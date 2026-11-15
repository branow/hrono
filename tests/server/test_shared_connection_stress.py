"""A test thread writing while the app's worker polls never wedges the run.

The pattern behind two hung suite runs (acceptance 2): a test hands
``create_app(connection=conn)`` a connection, then writes on that same
``conn`` outside ``Shared``'s lock while the job worker polls
(``jobs/store.py`` ``has_runnable``). The wait sits inside SQLite's C code, so
no Python timeout can end it. ``tests/conftest.py`` now gives the app a
connection of its own; this test runs the old pattern in a loop and must end.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from hrono.crypto.masterkey import reconcile
from hrono.db.database import open_database
from hrono.server.app import create_app
from tests.registry.test_delete_impact import _topic

KEY = Fernet.generate_key()
ROUNDS = 10
WRITES = 400


@pytest.mark.parametrize("batch", range(16))
def test_writing_beside_the_worker_ends(tmp_path: Path, batch: int) -> None:
    for n in range(ROUNDS):
        conn = open_database(tmp_path / f"hrono-{n}.db")
        reconcile(conn, KEY)
        app = create_app(connection=conn, master_key=KEY, key_id=1)
        with TestClient(app), conn:
            for i in range(WRITES):
                _topic(conn, "t", "a", f"p{i}.md")
        conn.close()
