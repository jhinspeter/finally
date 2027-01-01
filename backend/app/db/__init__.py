"""SQLite persistence: connection, schema, seed data and repository functions."""

from .connection import connect, transaction
from .repository import (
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
    set_cash,
    upsert_position,
)

__all__ = [
    "add_watchlist_entry",
    "connect",
    "delete_position",
    "get_cash",
    "get_last_snapshot_time",
    "get_position",
    "get_watchlist_entry",
    "insert_chat_message",
    "insert_snapshot",
    "insert_trade",
    "list_chat_messages",
    "list_positions",
    "list_snapshots",
    "list_trades",
    "list_watchlist",
    "remove_watchlist_entry",
    "set_cash",
    "transaction",
    "upsert_position",
]
