"""Massive (Polygon.io) API client for real market data."""

from __future__ import annotations

import asyncio
import logging

from massive import RESTClient
from massive.exceptions import BadResponse
from massive.rest.models import TickerSnapshot

from .cache import PriceCache
from .interface import MarketDataSource, OnTick, normalize_all, normalize_or_none
from .tickers import TickerError, normalize_ticker

logger = logging.getLogger(__name__)

NO_SNAPSHOT_ACCESS = (
    "This Massive API key's plan does not include snapshots, so no prices are available. "
    "A paid Massive stocks plan is needed; leave MASSIVE_API_KEY empty to use the simulator."
)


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


def _is_not_authorized(error: Exception) -> bool:
    """True for a 403: the plan does not include this endpoint."""
    return isinstance(error, BadResponse) and "NOT_AUTHORIZED" in str(error)


class MassiveDataSource(MarketDataSource):
    """MarketDataSource backed by the Massive (Polygon.io) REST API.

    Polls GET /v2/snapshot/locale/us/markets/stocks/tickers for all tracked
    tickers in a single API call, then writes the results to the PriceCache.
    Needs a paid plan: the free plan has no snapshot access (403).

    Prices are stamped with the time they were polled, not the provider's trade
    time, so charts line up with the simulator and delayed plans don't look stale.
    """

    def __init__(
        self,
        api_key: str,
        price_cache: PriceCache,
        poll_interval: float = 15.0,
        on_tick: OnTick | None = None,
    ) -> None:
        self._cache = price_cache
        self._on_tick = on_tick
        # No client-side retries: the poll loop is the retry, and retrying a 429
        # would spend the rate limit it is complaining about.
        self._client = RESTClient(api_key=api_key, retries=0)
        self._interval = poll_interval
        self._tickers: list[str] = []
        self._task: asyncio.Task | None = None
        # Serializes add/remove, so a remove during an add's lookup wins
        self._changes = asyncio.Lock()
        self._reported_no_access = False

    async def start(self, tickers: list[str]) -> None:
        self._tickers = normalize_all(tickers)
        # Poll before returning so the cache has data for the first request
        await self._poll_once()
        self._task = asyncio.create_task(self._poll_loop(), name="massive-poller")
        logger.info(
            "Massive poller started: %d tickers, %.1fs interval",
            len(self._tickers),
            self._interval,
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
        """Verify the ticker with the API, then track it."""
        ticker = normalize_ticker(ticker)
        async with self._changes:
            if ticker in self._tickers:
                return
            snapshots = await self._lookup(ticker)
            self._tickers.append(ticker)
            self._write_to_cache(snapshots)
        logger.info("Massive: added ticker %s", ticker)

    async def remove_ticker(self, ticker: str) -> None:
        ticker = normalize_or_none(ticker)
        if ticker is None:
            return
        async with self._changes:
            self._tickers = [t for t in self._tickers if t != ticker]
            self._cache.remove(ticker)
        logger.info("Massive: removed ticker %s", ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)

    # --- Internal ---

    async def _lookup(self, ticker: str) -> list[TickerSnapshot]:
        """Snapshot for a new ticker. Raises TickerError if it can't be accepted.

        The snapshot is empty for unknown tickers, but also for quiet ones after
        the nightly reset, so an empty snapshot is checked against the
        previous-day bar before the ticker is rejected.
        """
        try:
            snapshots = await asyncio.to_thread(self._fetch_snapshots, [ticker])
            if snapshots:
                return snapshots
            if await asyncio.to_thread(self._client.get_previous_close_agg, ticker):
                return []  # Valid, but no price until it trades
        except Exception as e:
            if _is_not_authorized(e):
                self._report_no_access()
                raise TickerError(f"Could not add {ticker}: market data is unavailable") from e
            logger.error("Massive lookup of %s failed: %s", ticker, e)
            raise TickerError(f"Could not verify {ticker} right now, try again shortly") from e
        raise TickerError(f"Unknown ticker: {ticker}")

    async def _poll_loop(self) -> None:
        """Poll on interval. The first poll already happened in start()."""
        while True:
            await asyncio.sleep(self._interval)
            await self._poll_once()

    async def _poll_once(self) -> None:
        """Fetch all tracked tickers. On failure the cache keeps its last prices."""
        if self._tickers:
            try:
                # RESTClient is synchronous: run it in a thread, with its own list
                snapshots = await asyncio.to_thread(self._fetch_snapshots, list(self._tickers))
                self._write_to_cache(snapshots)
            except Exception as e:
                # 401 bad key, 403 plan without snapshots, 429 rate limit, network errors.
                # Don't re-raise: the loop tries again on the next interval.
                if _is_not_authorized(e):
                    self._report_no_access()
                else:
                    logger.error("Massive poll failed: %s", e)
        self._notify_tick()

    def _report_no_access(self) -> None:
        """Log the free-plan problem clearly once, then quietly."""
        if not self._reported_no_access:
            self._reported_no_access = True
            logger.error(NO_SNAPSHOT_ACCESS)
        else:
            logger.debug("Massive poll failed: no snapshot access")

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
