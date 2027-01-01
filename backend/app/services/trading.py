"""Trading, portfolio valuation and watchlist rules (PLAN.md Sections 6-8)."""

from __future__ import annotations

import asyncio
import math
import sqlite3
from datetime import UTC, datetime, timedelta

from app import db
from app.market import MarketDataSource, PriceCache, normalize_ticker

from .errors import NotFoundError, TradingError

SNAPSHOT_INTERVAL = timedelta(seconds=30)
MIN_POSITION = 0.1  # A sell that would leave less than this sells everything


class TradingService:
    """The only code that changes cash, positions, trades and the watchlist.

    Also keeps the market data source tracking exactly watchlist ∪ positions.
    """

    def __init__(
        self, conn: sqlite3.Connection, cache: PriceCache, source: MarketDataSource
    ) -> None:
        self._conn = conn
        self._cache = cache
        self._source = source
        # Changes await the market data source between reading and writing the
        # database. One at a time, so that a ticker can't be untracked by one
        # request while another is starting to watch or buy it.
        self._changes = asyncio.Lock()

    # --- Portfolio ---

    def get_portfolio(self) -> dict:
        """Cash, positions and totals at current prices.

        A position without a cached price yet (Massive only) is valued at its
        average cost, so its P&L shows as 0 until a price arrives.
        """
        cash = db.get_cash(self._conn)
        positions = [self._value_position(row) for row in db.list_positions(self._conn)]
        positions_value = round(sum(p["market_value"] for p in positions), 2)
        return {
            "cash_balance": round(cash, 2),
            "positions_value": positions_value,
            "total_value": round(cash + positions_value, 2),
            "unrealized_pnl": round(sum(p["unrealized_pnl"] for p in positions), 2),
            "positions": positions,
        }

    async def execute_trade(self, ticker: str, side: str, quantity: float) -> dict:
        """Fill a market order at the cached price.

        Returns {"trade": ..., "portfolio": ...}. Raises TradingError or TickerError.
        A ticker that is not tracked yet is first added to the watchlist, and
        stays there even if the trade then fails.
        """
        if side not in ("buy", "sell"):
            raise TradingError("Side must be 'buy' or 'sell'")
        quantity = _validate_quantity(quantity)
        ticker = normalize_ticker(ticker)

        async with self._changes:
            if ticker not in self._source.get_tickers():
                await self._watch(ticker)
            price = self._cache.get_price(ticker)
            if price is None:
                raise TradingError(
                    f"No price available for {ticker} yet, try again in a few seconds"
                )

            # No await inside the transaction: the checks and writes are atomic
            with db.transaction(self._conn):
                if side == "buy":
                    self._buy(ticker, quantity, price)
                else:
                    quantity = self._sell(ticker, quantity, price)
                trade = db.insert_trade(self._conn, ticker, side, quantity, price)
                self._record_snapshot()
            portfolio = self.get_portfolio()

            if not self._is_needed(ticker):
                await self._source.remove_ticker(ticker)
        return {"trade": trade, "portfolio": portfolio}

    def record_snapshot_if_due(self) -> None:
        """Record the total value if the last snapshot is at least 30s old (on_tick)."""
        last = db.get_last_snapshot_time(self._conn)
        if last is None or datetime.now(UTC) - last >= SNAPSHOT_INTERVAL:
            with db.transaction(self._conn):
                self._record_snapshot()

    # --- Watchlist ---

    def get_watchlist(self) -> list[dict]:
        return db.list_watchlist(self._conn)

    async def add_to_watchlist(self, ticker: str) -> dict:
        """Watch a ticker. Idempotent. Raises TickerError if it is invalid or unknown."""
        ticker = normalize_ticker(ticker)
        async with self._changes:
            return await self._watch(ticker)

    async def remove_from_watchlist(self, ticker: str) -> None:
        """Stop watching a ticker. Its prices keep streaming while it is held."""
        ticker = normalize_ticker(ticker)
        async with self._changes:
            with db.transaction(self._conn):
                removed = db.remove_watchlist_entry(self._conn, ticker)
            if not removed:
                raise NotFoundError(f"{ticker} is not on the watchlist")
            if not self._is_needed(ticker):
                await self._source.remove_ticker(ticker)

    # --- Internal ---

    async def _watch(self, ticker: str) -> dict:
        # Track first: if the source rejects the ticker, no row is written
        if ticker not in self._source.get_tickers():
            await self._source.add_ticker(ticker)
        with db.transaction(self._conn):
            return db.add_watchlist_entry(self._conn, ticker)

    def _is_needed(self, ticker: str) -> bool:
        """True if the ticker is watched or held, so its prices must keep coming."""
        return bool(
            db.get_watchlist_entry(self._conn, ticker) or db.get_position(self._conn, ticker)
        )

    def _buy(self, ticker: str, quantity: float, price: float) -> None:
        cash = db.get_cash(self._conn)
        cost = round(quantity * price, 2)
        if cost > cash:
            raise TradingError("Insufficient cash")

        held, avg_cost = self._holding(ticker)
        new_quantity = round(held + quantity, 2)
        new_avg_cost = (held * avg_cost + quantity * price) / (held + quantity)
        db.upsert_position(self._conn, ticker, new_quantity, new_avg_cost)
        db.set_cash(self._conn, round(cash - cost, 2))

    def _sell(self, ticker: str, quantity: float, price: float) -> float:
        """Returns the quantity sold, which includes a swept residual."""
        held, avg_cost = self._holding(ticker)
        if quantity > held:
            raise TradingError("Insufficient shares")

        remaining = round(held - quantity, 2)
        if remaining < MIN_POSITION:
            quantity = held
            db.delete_position(self._conn, ticker)
        else:
            db.upsert_position(self._conn, ticker, remaining, avg_cost)
        proceeds = round(quantity * price, 2)
        db.set_cash(self._conn, round(db.get_cash(self._conn) + proceeds, 2))
        return quantity

    def _holding(self, ticker: str) -> tuple[float, float]:
        """Quantity held and average cost, (0, 0) if none."""
        position = db.get_position(self._conn, ticker)
        return (position["quantity"], position["avg_cost"]) if position else (0.0, 0.0)

    def _record_snapshot(self) -> None:
        """Insert a snapshot, unless a held ticker has no price yet: a guessed
        value would put a false jump in the P&L chart."""
        held = db.list_positions(self._conn)
        if all(row["ticker"] in self._cache for row in held):
            db.insert_snapshot(self._conn, self.get_portfolio()["total_value"])

    def _value_position(self, row: dict) -> dict:
        quantity, avg_cost = row["quantity"], row["avg_cost"]
        price = self._cache.get_price(row["ticker"])
        if price is None:
            price = avg_cost
        return {
            "ticker": row["ticker"],
            "quantity": quantity,
            "avg_cost": round(avg_cost, 2),
            "current_price": round(price, 2),
            "market_value": round(quantity * price, 2),
            "unrealized_pnl": round((price - avg_cost) * quantity, 2),
            "unrealized_pnl_percent": round((price / avg_cost - 1) * 100, 2) if avg_cost else 0.0,
        }


def _validate_quantity(quantity: float) -> float:
    """Round to 2 decimals. Rejects NaN, infinity and anything not above 0."""
    if not math.isfinite(quantity) or round(quantity, 2) <= 0:
        raise TradingError("Quantity must be at least 0.01")
    return round(quantity, 2)
