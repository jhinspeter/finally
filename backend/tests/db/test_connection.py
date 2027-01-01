"""Path resolution, lazy init, persistence and transactions."""

import sqlite3
from pathlib import Path

import pytest

from app.db import (
    add_watchlist_entry,
    connect,
    connection,
    get_cash,
    list_watchlist,
    remove_watchlist_entry,
    set_cash,
    transaction,
)
from app.db.schema import DEFAULT_WATCHLIST

TABLES = {
    "users_profile",
    "watchlist",
    "positions",
    "trades",
    "portfolio_snapshots",
    "chat_messages",
}


def table_names(conn):
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {row["name"] for row in rows} - {"sqlite_sequence"}


def tickers(conn):
    return [entry["ticker"] for entry in list_watchlist(conn)]


class TestInit:
    def test_fresh_database_has_schema_and_seed(self, conn):
        assert table_names(conn) == TABLES
        assert get_cash(conn) == 10000.0
        assert tickers(conn) == list(DEFAULT_WATCHLIST)
        assert len(DEFAULT_WATCHLIST) == 10

    def test_creates_missing_parent_directories(self, tmp_path):
        path = tmp_path / "a" / "b" / "finally.db"
        connect(path).close()
        assert path.exists()

    def test_empty_file_is_initialized(self, tmp_path):
        path = tmp_path / "finally.db"
        path.touch()
        conn = connect(path)
        assert get_cash(conn) == 10000.0
        conn.close()

    def test_missing_tables_are_added_and_data_is_kept(self, tmp_path):
        path = tmp_path / "finally.db"
        conn = connect(path)
        set_cash(conn, 42)
        conn.execute("DROP TABLE trades")
        conn.execute("DROP TABLE chat_messages")
        conn.close()

        conn = connect(path)
        assert table_names(conn) == TABLES
        assert get_cash(conn) == 42.0
        conn.close()

    def test_data_persists_and_is_not_reseeded(self, tmp_path):
        path = tmp_path / "finally.db"
        conn = connect(path)
        with transaction(conn):
            set_cash(conn, 1234.56)
            for ticker in DEFAULT_WATCHLIST:
                remove_watchlist_entry(conn, ticker)
        conn.close()

        conn = connect(path)
        assert get_cash(conn) == 1234.56
        assert tickers(conn) == []
        conn.close()

    def test_failed_seed_leaves_nothing_behind(self, tmp_path, monkeypatch):
        path = tmp_path / "finally.db"
        with monkeypatch.context() as patch:
            patch.setattr(connection, "DEFAULT_WATCHLIST", ("AAPL", object()))
            with pytest.raises(sqlite3.Error):
                connect(path)

        raw = sqlite3.connect(path)
        assert raw.execute("SELECT count(*) FROM sqlite_master").fetchone() == (0,)
        raw.close()

        conn = connect(path)
        assert tickers(conn) == list(DEFAULT_WATCHLIST)
        conn.close()


class TestPath:
    def test_environment_variable(self, tmp_path, monkeypatch):
        path = tmp_path / "env.db"
        monkeypatch.setenv("FINALLY_DB_PATH", str(path))
        connect().close()
        assert path.exists()

    def test_argument_wins_over_environment(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FINALLY_DB_PATH", str(tmp_path / "env.db"))
        connect(tmp_path / "arg.db").close()
        assert [p.name for p in tmp_path.iterdir()] == ["arg.db"]

    @pytest.mark.parametrize("value", [None, ""])
    def test_default_when_environment_is_unset_or_empty(self, tmp_path, monkeypatch, value):
        if value is None:
            monkeypatch.delenv("FINALLY_DB_PATH", raising=False)
        else:
            monkeypatch.setenv("FINALLY_DB_PATH", value)
        monkeypatch.setattr(connection, "_DEFAULT_PATH", tmp_path / "default.db")
        connect().close()
        assert (tmp_path / "default.db").exists()

    def test_default_path_is_in_the_project_root(self):
        root = Path(__file__).resolve().parents[3]
        assert connection._DEFAULT_PATH == root / "db" / "finally.db"


class TestTransaction:
    def test_commit_is_visible_to_another_connection(self, tmp_path):
        path = tmp_path / "finally.db"
        conn, other = connect(path), connect(path)
        with transaction(conn):
            set_cash(conn, 500)
            assert get_cash(other) == 10000.0
        assert get_cash(other) == 500.0
        conn.close()
        other.close()

    def test_exception_rolls_back_every_write(self, conn):
        with pytest.raises(RuntimeError):
            with transaction(conn):
                set_cash(conn, 1)
                add_watchlist_entry(conn, "PYPL")
                raise RuntimeError
        assert not conn.in_transaction
        assert get_cash(conn) == 10000.0
        assert "PYPL" not in tickers(conn)

    def test_usable_after_rollback(self, conn):
        with pytest.raises(RuntimeError):
            with transaction(conn):
                raise RuntimeError
        with transaction(conn):
            set_cash(conn, 7)
        assert get_cash(conn) == 7.0

    def test_nesting_fails_and_rolls_back_the_outer_block(self, conn):
        with pytest.raises(sqlite3.OperationalError):
            with transaction(conn):
                set_cash(conn, 1)
                with transaction(conn):
                    pass
        assert not conn.in_transaction
        assert get_cash(conn) == 10000.0
