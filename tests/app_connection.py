"""The connection the app uses is never the one a test writes on.

A test hands ``create_app(connection=conn)`` a connection, then writes on it
while the app's job worker polls. The app used to adopt that very connection,
so the test thread and the worker ran on one sqlite3 handle with no lock
between them, and two suite runs in eight hung inside SQLite's C code
(acceptance 2, E081). ``tests/conftest.py`` installs ``OwnConnection`` for
every test: the app gets a second connection to the same file, the way the
real app and its CLI clients never share one. A connection with no file
(``:memory:``) cannot be split and is adopted as it was, as is any test
marked ``adopts_raw_connection`` (the one that tests ``adopt`` itself).

A test that wants to watch what the app runs (a trace callback) takes the
app's connection with ``of(conn)``.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from hrono.db import database
from hrono.db.database import Database

_own: dict[int, sqlite3.Connection] = {}
raw = False


class OwnConnection(Database):
    @classmethod
    def adopt(cls, connection: sqlite3.Connection) -> Database:
        row = connection.execute("PRAGMA database_list").fetchone()
        if raw or not row or not row[2]:
            return super().adopt(connection)
        own = database.open_database(Path(row[2]))
        _own[id(connection)] = own
        return super().adopt(own)


def of(connection: sqlite3.Connection) -> sqlite3.Connection:
    """The connection the app opened beside ``connection``."""
    return _own[id(connection)]


def reset() -> None:
    """Close every connection the app opened, after the test."""
    for own in _own.values():
        own.close()
    _own.clear()
