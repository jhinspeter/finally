"""Opening the database: path resolution, explicit transactions, lazy schema and seed."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .schema import CREATE_TABLES, DEFAULT_CASH, DEFAULT_USER_ID, DEFAULT_WATCHLIST
from .timestamps import utc_now

_DEFAULT_PATH = Path(__file__).resolve().parents[3] / "db" / "finally.db"


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """Open the database, creating the directory, tables and seed data if missing.

    Without `path`, uses FINALLY_DB_PATH, then `<project root>/db/finally.db`.
    """
    target = str(path or os.environ.get("FINALLY_DB_PATH") or _DEFAULT_PATH)
    if target != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)

    # isolation_level=None stops sqlite3 from opening transactions implicitly:
    # transaction() is the only thing that does.
    conn = sqlite3.connect(target, isolation_level=None, check_same_thread=False)
    conn.row_factory = _dict_row
    try:
        with transaction(conn):
            for statement in CREATE_TABLES:
                conn.execute(statement)
            _seed_if_new(conn)
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """Commit on success, roll back on any exception. Cannot be nested."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except BaseException:
        conn.rollback()
        raise


def _dict_row(cursor: sqlite3.Cursor, row: tuple) -> dict:
    return {column[0]: value for column, value in zip(cursor.description, row, strict=True)}


def _seed_if_new(conn: sqlite3.Connection) -> None:
    """Seed only when the profile is missing, so an emptied watchlist stays empty."""
    now = utc_now()
    created = conn.execute(
        "INSERT OR IGNORE INTO users_profile (id, cash_balance, created_at) VALUES (?, ?, ?)",
        (DEFAULT_USER_ID, DEFAULT_CASH, now),
    ).rowcount
    if created:
        conn.executemany(
            "INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES (?, ?, ?)",
            [(DEFAULT_USER_ID, ticker, now) for ticker in DEFAULT_WATCHLIST],
        )
