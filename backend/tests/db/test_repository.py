"""Repository functions, table by table."""

import re
import sqlite3
from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.db import (
    add_watchlist_entry,
    delete_position,
    get_cash,
    get_last_snapshot_time,
    get_position,
    get_watchlist_entry,
    insert_chat_message,
    insert_snapshot,
    insert_trade,
    list_chat_messages,
    list_positions,
    list_snapshots,
    list_trades,
    list_watchlist,
    remove_watchlist_entry,
    repository,
    set_cash,
    upsert_position,
)

TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
NOON = datetime(2026, 12, 23, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def clock(monkeypatch):
    """Freeze the stored timestamps; call it to set the time."""

    def set_time(text):
        monkeypatch.setattr(repository, "utc_now", lambda: text)

    set_time("2026-12-23T12:00:00Z")
    return set_time


def test_cash_is_rounded(conn):
    set_cash(conn, 8082.504999)
    assert get_cash(conn) == 8082.5


class TestWatchlist:
    def test_add_appends_and_returns_the_entry(self, conn):
        entry = add_watchlist_entry(conn, "PYPL")
        assert entry.keys() == {"ticker", "added_at"}
        assert TIMESTAMP.fullmatch(entry["added_at"])
        assert list_watchlist(conn)[-1] == entry == get_watchlist_entry(conn, "PYPL")

    def test_add_is_idempotent(self, conn, clock):
        first = add_watchlist_entry(conn, "PYPL")
        clock("2026-12-24T00:00:00Z")
        assert add_watchlist_entry(conn, "PYPL") == first
        assert len(list_watchlist(conn)) == 11

    def test_remove(self, conn):
        assert remove_watchlist_entry(conn, "AAPL") is True
        assert remove_watchlist_entry(conn, "AAPL") is False
        assert get_watchlist_entry(conn, "AAPL") is None

    def test_readded_ticker_goes_last(self, conn):
        remove_watchlist_entry(conn, "AAPL")
        add_watchlist_entry(conn, "AAPL")
        assert list_watchlist(conn)[-1]["ticker"] == "AAPL"


class TestPositions:
    def test_insert_then_update(self, conn, clock):
        upsert_position(conn, "AAPL", 10, 191.75)
        upsert_position(conn, "TSLA", 1, 250)
        clock("2026-12-23T13:00:00Z")
        upsert_position(conn, "AAPL", 15, 192.123456)
        assert list_positions(conn) == [
            {
                "ticker": "AAPL",
                "quantity": 15.0,
                "avg_cost": 192.123456,  # not rounded
                "updated_at": "2026-12-23T13:00:00Z",
            },
            {
                "ticker": "TSLA",
                "quantity": 1.0,
                "avg_cost": 250.0,
                "updated_at": "2026-12-23T12:00:00Z",
            },
        ]

    def test_quantity_is_rounded(self, conn):
        upsert_position(conn, "AAPL", 0.1 + 0.2, 100)
        assert get_position(conn, "AAPL")["quantity"] == 0.3

    def test_delete(self, conn):
        upsert_position(conn, "AAPL", 1, 100)
        delete_position(conn, "AAPL")
        assert get_position(conn, "AAPL") is None
        assert list_positions(conn) == []


class TestTrades:
    def test_returned_trade_matches_the_stored_one(self, conn, clock):
        trade = insert_trade(conn, "AAPL", "buy", 10.001, 191.754)
        assert trade == {
            "id": 1,
            "ticker": "AAPL",
            "side": "buy",
            "quantity": 10.0,
            "price": 191.75,
            "executed_at": "2026-12-23T12:00:00Z",
        }
        assert list_trades(conn) == [trade]

    def test_newest_first_with_limit_when_timestamps_tie(self, conn, clock):
        for quantity in (1, 2, 3):
            insert_trade(conn, "AAPL", "buy", quantity, 100)
        assert [t["quantity"] for t in list_trades(conn, limit=2)] == [3.0, 2.0]

    def test_invalid_side_is_rejected(self, conn):
        with pytest.raises(sqlite3.IntegrityError):
            insert_trade(conn, "AAPL", "hold", 1, 100)


class TestSnapshots:
    def test_since_is_inclusive_and_oldest_first(self, conn, clock):
        for minute, value in ((0, 1.0), (1, 2.0), (2, 3.004)):
            clock(f"2026-12-23T12:0{minute}:00Z")
            insert_snapshot(conn, value)
        assert list_snapshots(conn, NOON + timedelta(minutes=1)) == [
            {"total_value": 2.0, "recorded_at": "2026-12-23T12:01:00Z"},
            {"total_value": 3.0, "recorded_at": "2026-12-23T12:02:00Z"},
        ]

    def test_since_in_another_timezone(self, conn, clock):
        insert_snapshot(conn, 1)
        since = NOON.astimezone(timezone(timedelta(hours=5)))
        assert len(list_snapshots(conn, since)) == 1
        assert list_snapshots(conn, since + timedelta(seconds=1)) == []

    def test_since_with_microseconds_is_compared_by_the_second(self, conn, clock):
        insert_snapshot(conn, 1)
        assert len(list_snapshots(conn, NOON + timedelta(microseconds=500_000))) == 1

    def test_last_snapshot_time(self, conn, clock):
        assert get_last_snapshot_time(conn) is None
        insert_snapshot(conn, 1)
        clock("2026-12-23T12:00:30Z")
        insert_snapshot(conn, 1)
        last = get_last_snapshot_time(conn)
        assert last == NOON + timedelta(seconds=30)
        assert last.utcoffset() == timedelta(0)

    def test_real_clock_is_utc(self, conn):
        insert_snapshot(conn, 1)
        age = datetime.now(UTC) - get_last_snapshot_time(conn)
        assert timedelta(0) <= age < timedelta(seconds=5)


class TestChatMessages:
    def test_actions_round_trip(self, conn):
        actions = {"trades": [{"ticker": "AAPL", "quantity": 1.5}], "watchlist_changes": []}
        user = insert_chat_message(conn, "user", "Buy — now")
        assistant = insert_chat_message(conn, "assistant", "Done", actions)
        assert user["actions"] is None
        assert assistant["actions"] == actions
        assert assistant.keys() == {"id", "role", "content", "actions", "created_at"}
        assert list_chat_messages(conn) == [user, assistant]

    def test_empty_actions_are_not_null(self, conn):
        insert_chat_message(conn, "assistant", "Hi", {})
        assert list_chat_messages(conn)[0]["actions"] == {}

    def test_last_messages_oldest_first_when_timestamps_tie(self, conn, clock):
        for content in "abcd":
            insert_chat_message(conn, "user", content)
        assert [m["content"] for m in list_chat_messages(conn, limit=2)] == ["c", "d"]


def test_users_are_isolated(conn):
    add_watchlist_entry(conn, "AAPL", user_id="other")
    upsert_position(conn, "AAPL", 1, 100, user_id="other")
    insert_trade(conn, "AAPL", "buy", 1, 100, user_id="other")
    insert_snapshot(conn, 1, user_id="other")
    insert_chat_message(conn, "user", "hi", user_id="other")

    assert len(list_watchlist(conn)) == 10
    assert len(list_watchlist(conn, user_id="other")) == 1
    assert list_positions(conn) == list_trades(conn) == list_chat_messages(conn) == []
    assert get_last_snapshot_time(conn) is None
    assert list_snapshots(conn, NOON) == []
