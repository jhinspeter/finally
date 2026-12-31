"""Integration tests for SimulatorDataSource."""

import asyncio
from unittest.mock import MagicMock

import pytest

from app.market.cache import PriceCache
from app.market.seed_prices import SEED_PRICES
from app.market.simulator import SimulatorDataSource
from app.market.tickers import TickerError


async def wait_for_calls(cb: MagicMock, count: int) -> None:
    async with asyncio.timeout(5):
        while cb.call_count < count:
            await asyncio.sleep(0.005)


class TestSimulatorDataSource:
    """Integration tests for the SimulatorDataSource."""

    async def test_start_populates_cache(self):
        """Test that start() immediately populates the cache."""
        cache = PriceCache()
        source = SimulatorDataSource(price_cache=cache, update_interval=0.1)
        await source.start(["AAPL", "GOOGL"])

        # Cache should have seed prices immediately (before first loop tick)
        assert cache.get("AAPL") is not None
        assert cache.get("GOOGL") is not None

        await source.stop()

    async def test_prices_update_over_time(self):
        """Test that prices are updated periodically."""
        cache = PriceCache()
        tick = MagicMock()
        source = SimulatorDataSource(price_cache=cache, update_interval=0.01, on_tick=tick)
        await source.start(["NVDA"])  # Most volatile: moves on ~96% of steps

        await wait_for_calls(tick, 10)
        assert cache.get_price("NVDA") != SEED_PRICES["NVDA"]

        await source.stop()

    async def test_open_price_is_seed_price(self):
        """The cache is seeded before the first step, so the session opens at the seed."""
        cache = PriceCache()
        tick = MagicMock()
        source = SimulatorDataSource(price_cache=cache, update_interval=0.01, on_tick=tick)
        await source.start(["AAPL"])
        await wait_for_calls(tick, 3)
        assert cache.get("AAPL").open_price == SEED_PRICES["AAPL"]
        await source.stop()

    async def test_stop_is_clean(self):
        """Test that stop() is clean and idempotent."""
        cache = PriceCache()
        source = SimulatorDataSource(price_cache=cache, update_interval=0.1)
        await source.start(["AAPL"])
        await source.stop()
        # Double stop should not raise
        await source.stop()

    async def test_add_ticker(self):
        """Test adding a ticker dynamically."""
        cache = PriceCache()
        source = SimulatorDataSource(price_cache=cache, update_interval=0.1)
        await source.start(["AAPL"])

        await source.add_ticker("TSLA")
        assert "TSLA" in source.get_tickers()
        assert cache.get("TSLA") is not None

        await source.stop()

    async def test_remove_ticker(self):
        """Test removing a ticker."""
        cache = PriceCache()
        source = SimulatorDataSource(price_cache=cache, update_interval=0.1)
        await source.start(["AAPL", "TSLA"])

        await source.remove_ticker("TSLA")
        assert "TSLA" not in source.get_tickers()
        assert cache.get("TSLA") is None

        await source.stop()

    async def test_get_tickers(self):
        """Test getting the list of active tickers."""
        cache = PriceCache()
        source = SimulatorDataSource(price_cache=cache, update_interval=0.1)
        await source.start(["AAPL", "GOOGL"])

        tickers = source.get_tickers()
        assert set(tickers) == {"AAPL", "GOOGL"}

        await source.stop()

    async def test_empty_start(self):
        """Test starting with no tickers."""
        cache = PriceCache()
        source = SimulatorDataSource(price_cache=cache, update_interval=0.1)
        await source.start([])

        assert len(cache) == 0
        assert source.get_tickers() == []

        await source.stop()

    async def test_exception_resilience(self):
        """Test that simulator continues running after errors."""
        cache = PriceCache()
        source = SimulatorDataSource(price_cache=cache, update_interval=0.05)

        # Start with a valid ticker
        await source.start(["AAPL"])

        # Wait for some updates
        await asyncio.sleep(0.15)

        # Task should still be running
        assert source._task is not None
        assert not source._task.done()

        await source.stop()

    async def test_custom_update_interval(self):
        """Test that the loop runs at the given interval."""
        tick = MagicMock()
        source = SimulatorDataSource(price_cache=PriceCache(), update_interval=0.01, on_tick=tick)
        await source.start(["AAPL"])
        start = asyncio.get_running_loop().time()
        await wait_for_calls(tick, 6)
        elapsed = asyncio.get_running_loop().time() - start
        await source.stop()
        assert elapsed < 1.0  # 6 steps at 0.01s; the default 0.5s would take 3s

    async def test_custom_event_probability(self):
        """Test creating source with custom event probability."""
        cache = PriceCache()
        # Very high event probability for testing
        source = SimulatorDataSource(price_cache=cache, update_interval=0.1, event_probability=1.0)
        await source.start(["AAPL"])

        # Just verify it starts and stops cleanly
        await asyncio.sleep(0.2)
        await source.stop()

    async def test_add_ticker_validates(self):
        """Test that add_ticker normalizes symbols and rejects invalid ones."""
        source = SimulatorDataSource(price_cache=PriceCache())
        await source.start([])
        await source.add_ticker(" pypl ")
        with pytest.raises(TickerError, match="Invalid ticker: BRK.B"):
            await source.add_ticker("BRK.B")
        assert source.get_tickers() == ["PYPL"]
        await source.stop()

    async def test_start_normalizes_and_skips_invalid(self):
        cache = PriceCache()
        source = SimulatorDataSource(price_cache=cache)
        await source.start([" aapl ", "AAPL", "BRK.B"])
        assert source.get_tickers() == ["AAPL"]
        assert set(cache.get_all()) == {"AAPL"}
        await source.stop()

    async def test_remove_normalizes_and_ignores_invalid(self):
        cache = PriceCache()
        source = SimulatorDataSource(price_cache=cache)
        await source.start(["AAPL"])
        await source.remove_ticker("BRK.B")  # No-op, no error
        await source.remove_ticker(" aapl ")
        assert source.get_tickers() == []
        assert "AAPL" not in cache
        await source.stop()
