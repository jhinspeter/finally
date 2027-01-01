"""Queries for every table. Rows come back as plain dicts.

Write functions do not manage transactions: wrap them in `transaction(conn)`.
Tickers must already be normalized.
"""

import json
import sqlite3
from datetime import datetime

from .schema import DEFAULT_USER_ID
from .timestamps import from_timestamp, to_timestamp, utc_now


def _round2(value: float) -> float:
    return round(float(value), 2)


# --- Cash ---


def get_cash(conn: sqlite3.Connection, user_id: str = DEFAULT_USER_ID) -> float:
    row = conn.execute("SELECT cash_balance FROM users_profile WHERE id = ?", (user_id,)).fetchone()
    return row["cash_balance"]


def set_cash(conn: sqlite3.Connection, amount: float, user_id: str = DEFAULT_USER_ID) -> None:
    conn.execute(
        "UPDATE users_profile SET cash_balance = ? WHERE id = ?", (_round2(amount), user_id)
    )


# --- Watchlist ---


def list_watchlist(conn: sqlite3.Connection, user_id: str = DEFAULT_USER_ID) -> list[dict]:
    """All entries, in insertion order."""
    return conn.execute(
        "SELECT ticker, added_at FROM watchlist WHERE user_id = ? ORDER BY id", (user_id,)
    ).fetchall()


def get_watchlist_entry(
    conn: sqlite3.Connection, ticker: str, user_id: str = DEFAULT_USER_ID
) -> dict | None:
    return conn.execute(
        "SELECT ticker, added_at FROM watchlist WHERE user_id = ? AND ticker = ?",
        (user_id, ticker),
    ).fetchone()


def add_watchlist_entry(
    conn: sqlite3.Connection, ticker: str, user_id: str = DEFAULT_USER_ID
) -> dict:
    """Add a ticker if needed and return its entry, new or existing."""
    conn.execute(
        "INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES (?, ?, ?)",
        (user_id, ticker, utc_now()),
    )
    return get_watchlist_entry(conn, ticker, user_id)


def remove_watchlist_entry(
    conn: sqlite3.Connection, ticker: str, user_id: str = DEFAULT_USER_ID
) -> bool:
    """Return False if the ticker was not on the watchlist."""
    cursor = conn.execute(
        "DELETE FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, ticker)
    )
    return cursor.rowcount > 0


# --- Positions ---


def list_positions(conn: sqlite3.Connection, user_id: str = DEFAULT_USER_ID) -> list[dict]:
    """All open positions, oldest first."""
    return conn.execute(
        "SELECT ticker, quantity, avg_cost, updated_at FROM positions WHERE user_id = ? ORDER BY id",
        (user_id,),
    ).fetchall()


def get_position(
    conn: sqlite3.Connection, ticker: str, user_id: str = DEFAULT_USER_ID
) -> dict | None:
    return conn.execute(
        "SELECT ticker, quantity, avg_cost, updated_at FROM positions "
        "WHERE user_id = ? AND ticker = ?",
        (user_id, ticker),
    ).fetchone()


def upsert_position(
    conn: sqlite3.Connection,
    ticker: str,
    quantity: float,
    avg_cost: float,
    user_id: str = DEFAULT_USER_ID,
) -> None:
    """Create or replace a position. `avg_cost` is stored unrounded to avoid drift."""
    conn.execute(
        "INSERT INTO positions (user_id, ticker, quantity, avg_cost, updated_at) "
        "VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT (user_id, ticker) DO UPDATE SET "
        "quantity = excluded.quantity, avg_cost = excluded.avg_cost, "
        "updated_at = excluded.updated_at",
        (user_id, ticker, _round2(quantity), avg_cost, utc_now()),
    )


def delete_position(conn: sqlite3.Connection, ticker: str, user_id: str = DEFAULT_USER_ID) -> None:
    conn.execute("DELETE FROM positions WHERE user_id = ? AND ticker = ?", (user_id, ticker))


# --- Trades ---


def insert_trade(
    conn: sqlite3.Connection,
    ticker: str,
    side: str,
    quantity: float,
    price: float,
    user_id: str = DEFAULT_USER_ID,
) -> dict:
    """Log a trade and return it in the API shape."""
    trade = {
        "ticker": ticker,
        "side": side,
        "quantity": _round2(quantity),
        "price": _round2(price),
        "executed_at": utc_now(),
    }
    cursor = conn.execute(
        "INSERT INTO trades (user_id, ticker, side, quantity, price, executed_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, *trade.values()),
    )
    return {"id": cursor.lastrowid, **trade}


def list_trades(
    conn: sqlite3.Connection, limit: int = 100, user_id: str = DEFAULT_USER_ID
) -> list[dict]:
    """The last `limit` trades, newest first."""
    return conn.execute(
        "SELECT id, ticker, side, quantity, price, executed_at FROM trades "
        "WHERE user_id = ? ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()


# --- Portfolio snapshots ---


def insert_snapshot(
    conn: sqlite3.Connection, total_value: float, user_id: str = DEFAULT_USER_ID
) -> None:
    conn.execute(
        "INSERT INTO portfolio_snapshots (user_id, total_value, recorded_at) VALUES (?, ?, ?)",
        (user_id, _round2(total_value), utc_now()),
    )


def list_snapshots(
    conn: sqlite3.Connection, since: datetime, user_id: str = DEFAULT_USER_ID
) -> list[dict]:
    """Snapshots recorded at or after `since` (timezone-aware), oldest first."""
    return conn.execute(
        "SELECT total_value, recorded_at FROM portfolio_snapshots "
        "WHERE user_id = ? AND recorded_at >= ? ORDER BY id",
        (user_id, to_timestamp(since)),
    ).fetchall()


def get_last_snapshot_time(
    conn: sqlite3.Connection, user_id: str = DEFAULT_USER_ID
) -> datetime | None:
    """When the latest snapshot was recorded, as timezone-aware UTC."""
    row = conn.execute(
        "SELECT recorded_at FROM portfolio_snapshots WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    return from_timestamp(row["recorded_at"]) if row else None


# --- Chat messages ---


def insert_chat_message(
    conn: sqlite3.Connection,
    role: str,
    content: str,
    actions: dict | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> dict:
    """Store a message and return it in the API shape."""
    created_at = utc_now()
    encoded = None if actions is None else json.dumps(actions)
    cursor = conn.execute(
        "INSERT INTO chat_messages (user_id, role, content, actions, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, role, content, encoded, created_at),
    )
    return {
        "id": cursor.lastrowid,
        "role": role,
        "content": content,
        "actions": actions,
        "created_at": created_at,
    }


def list_chat_messages(
    conn: sqlite3.Connection, limit: int = 50, user_id: str = DEFAULT_USER_ID
) -> list[dict]:
    """The last `limit` messages, oldest first, with `actions` decoded."""
    rows = conn.execute(
        "SELECT id, role, content, actions, created_at FROM chat_messages "
        "WHERE user_id = ? ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    for row in rows:
        if row["actions"] is not None:
            row["actions"] = json.loads(row["actions"])
    return rows[::-1]
