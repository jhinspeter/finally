"""Massive (Polygon.io) API client for real market data."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from massive import RESTClient
from massive.rest.models import TickerSnapshot

from .cache import PriceCache
from .interface import MarketDataSource
from .tickers import TickerError, normalize_ticker

logger = logging.getLogger(__name__)


def snapshot_price(snap: TickerSnapshot) -> float | None:
    """Best available price in a snapshot, or None.

    last_trade is missing on plans without trade data, and the minute and day
    bars are empty (0) between the nightly reset and the first trade of the day.
    """
    candidates = (
        snap.last_trade.price if snap.last_trade else None,
        snap.min.close if snap.min else None,
        snap.day.close if snap.day else None,
        snap.prev_day.close if snap.prev_day else None,
    )
    return next((price for price in candidates if price), None)


class MassiveDataSource(MarketDataSource):
    """MarketDataSource backed by the Massive (Polygon.io) REST API.

    Polls GET /v2/snapshot/locale/us/markets/stocks/tickers for all tracked
    tickers in a single API call, then writes the results to the PriceCache.
    """

    def __init__(
        self,
        api_key: str,
        price_cache: PriceCache,
        poll_interval: float = 15.0,
        on_tick: Callable[[], None] | None = None,
    ) -> None:
        self._cache = price_cache
        self._on_tick = on_tick
        # No client-side retries: the poll loop is the retry, and retrying a 429
        # would spend the rate limit it is complaining about.
        self._client = RESTClient(api_key=api_key, retries=0)
        self._interval = poll_interval
        self._tickers: list[str] = []
        self._task: asyncio.Task | None = None

    async def start(self, tickers: list[str]) -> None:
        self._tickers = list(dict.fromkeys(tickers))
        # Poll before returning so the cache has data for the first request
        await self._poll_once()
        self._task = asyncio.create_task(self._poll_loop(), name="massive-poller")
        logger.info(
            "Massive poller started: %d tickers, %.1fs interval", len(tickers), self._interval
        )

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        logger.info("Massive poller stopped")

    async def add_ticker(self, ticker: str) -> None:
        """Verify the ticker with one API call, then track it."""
        ticker = normalize_ticker(ticker)
        if ticker in self._tickers:
            return
        try:
            snapshots = await asyncio.to_thread(self._fetch_snapshots, [ticker])
        except Exception as e:
            logger.error("Massive lookup of %s failed: %s", ticker, e)
            raise TickerError(f"Could not verify {ticker} right now, try again shortly") from e
        if not snapshots:
            raise TickerError(f"Unknown ticker: {ticker}")

        if ticker not in self._tickers:  # A concurrent add may have won the race
            self._tickers.append(ticker)
        self._write_to_cache(snapshots)
        logger.info("Massive: added ticker %s", ticker)

    async def remove_ticker(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        self._tickers = [t for t in self._tickers if t != ticker]
        self._cache.remove(ticker)
        logger.info("Massive: removed ticker %s", ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)

    # --- Internal ---

    async def _poll_loop(self) -> None:
        """Poll on interval. The first poll already happened in start()."""
        while True:
            await asyncio.sleep(self._interval)
            await self._poll_once()

    async def _poll_once(self) -> None:
        """Fetch all tracked tickers. On failure the cache keeps its last prices."""
        if not self._tickers:
            return
        try:
            # RESTClient is synchronous: run it in a thread, with its own list
            snapshots = await asyncio.to_thread(self._fetch_snapshots, list(self._tickers))
            self._write_to_cache(snapshots)
            if self._on_tick:
                self._on_tick()
        except Exception as e:
            # 401 bad key, 403 plan without snapshots, 429 rate limit, network errors.
            # Don't re-raise: the loop tries again on the next interval.
            logger.error("Massive poll failed: %s", e)

    def _write_to_cache(self, snapshots: list[TickerSnapshot]) -> None:
        for snap in snapshots:
            # The ticker may have been removed while the request was in flight
            if snap.ticker not in self._tickers:
                continue
            price = snapshot_price(snap)
            if price is None:
                logger.warning("Massive: no price in snapshot for %s", snap.ticker)
                continue
            self._cache.update(ticker=snap.ticker, price=price)

    def _fetch_snapshots(self, tickers: list[str]) -> list[TickerSnapshot]:
        """Synchronous call to the Massive REST API. Runs in a thread."""
        # Pass the plain string: the SnapshotMarketType enum builds a wrong URL
        return self._client.get_snapshot_all(market_type="stocks", tickers=tickers)
