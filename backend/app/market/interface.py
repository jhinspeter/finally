"""Abstract interface for market data sources."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections.abc import Callable

from .tickers import TickerError, normalize_ticker

logger = logging.getLogger(__name__)

OnTick = Callable[[], None]


class MarketDataSource(ABC):
    """Contract for market data providers.

    Implementations push price updates into a shared PriceCache on their own
    schedule. Downstream code never calls the data source directly for prices —
    it reads from the cache.

    Every method that takes a ticker normalizes it (trim, uppercase), so callers
    may pass raw input.

    Lifecycle:
        source = create_market_data_source(cache, on_tick=...)
        await source.start(["AAPL", "GOOGL", ...])
        # ... app runs ...
        await source.add_ticker("TSLA")
        await source.remove_ticker("GOOGL")
        # ... app shutting down ...
        await source.stop()

    on_tick, if given, is called on the event loop at the end of every update
    cycle, whether or not the cycle produced prices (so portfolio snapshots have
    no gaps). It must be quick. If it raises, the error is logged and prices go on.
    """

    _on_tick: OnTick | None = None

    @abstractmethod
    async def start(self, tickers: list[str]) -> None:
        """Begin producing price updates for the given tickers.

        Fills the cache where possible before returning, then starts a background
        task. Invalid symbols are skipped with a warning. Call exactly once.
        """

    @abstractmethod
    async def stop(self) -> None:
        """Stop the background task. Safe to call more than once.

        After stop(), the source will not write to the cache again.
        """

    @abstractmethod
    async def add_ticker(self, ticker: str) -> None:
        """Start tracking a ticker. No-op if already tracked.

        Raises TickerError if the symbol is not 1-5 letters, or if the provider
        does not accept it. The message is safe to show the user. Call only
        after start().
        """

    @abstractmethod
    async def remove_ticker(self, ticker: str) -> None:
        """Stop tracking a ticker and drop it from the cache.

        No-op if not tracked, including for invalid symbols. The caller must
        first check that no position is held in it.
        """

    @abstractmethod
    def get_tickers(self) -> list[str]:
        """Return the currently tracked tickers."""

    def _notify_tick(self) -> None:
        """Run the on_tick callback. A failing callback must not stop the prices."""
        if self._on_tick is None:
            return
        try:
            self._on_tick()
        except Exception:
            logger.exception("on_tick callback failed")


def normalize_all(tickers: list[str]) -> list[str]:
    """Normalize and de-duplicate tickers, keeping order. Skips invalid ones."""
    result: list[str] = []
    for raw in tickers:
        try:
            ticker = normalize_ticker(raw)
        except TickerError:
            logger.warning("Skipping invalid ticker %r", raw)
            continue
        if ticker not in result:
            result.append(ticker)
    return result


def normalize_or_none(raw: str) -> str | None:
    """Normalized ticker, or None if the symbol is invalid."""
    try:
        return normalize_ticker(raw)
    except TickerError:
        return None
