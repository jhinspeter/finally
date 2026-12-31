"""Tests for open_price / session_change_percent and the on_tick callback."""

import asyncio
from unittest.mock import MagicMock

from app.market.cache import PriceCache
from app.market.factory import create_market_data_source
from app.market.models import PriceUpdate
from app.market.simulator import SimulatorDataSource


class TestSessionOpen:
    def test_first_update_sets_open_price(self):
        cache = PriceCache()
        u = cache.update("AAPL", 190.0)
        assert u.open_price == 190.0
        assert u.session_change_percent == 0.0

    def test_open_price_sticks(self):
        cache = PriceCache()
        cache.update("AAPL", 190.0)
        u = cache.update("AAPL", 191.9)
        assert u.open_price == 190.0
        assert u.session_change_percent == 1.0

    def test_negative_session_change(self):
        cache = PriceCache()
        cache.update("AAPL", 200.0)
        assert cache.update("AAPL", 190.0).session_change_percent == -5.0

    def test_open_price_resets_after_remove(self):
        cache = PriceCache()
        cache.update("AAPL", 190.0)
        cache.update("AAPL", 195.0)
        cache.remove("AAPL")
        u = cache.update("AAPL", 200.0)
        assert u.open_price == 200.0

    def test_to_dict_fields(self):
        cache = PriceCache()
        cache.update("AAPL", 190.0)
        d = cache.update("AAPL", 191.9).to_dict()
        assert d["open_price"] == 190.0
        assert d["session_change_percent"] == 1.0

    def test_zero_open_is_safe(self):
        u = PriceUpdate(ticker="X", price=1.0, previous_price=0.0, open_price=0.0)
        assert u.session_change_percent == 0.0


async def wait_for_calls(cb: MagicMock, count: int) -> None:
    async with asyncio.timeout(5):
        while cb.call_count < count:
            await asyncio.sleep(0.005)


class TestOnTick:
    async def test_simulator_calls_on_tick(self):
        cb = MagicMock()
        source = SimulatorDataSource(PriceCache(), update_interval=0.01, on_tick=cb)
        await source.start(["AAPL", "GOOGL"])
        await wait_for_calls(cb, 3)
        await source.stop()

    async def test_simulator_ticks_without_tickers(self):
        """Snapshots must not stop just because nothing is tracked."""
        cb = MagicMock()
        source = SimulatorDataSource(PriceCache(), update_interval=0.01, on_tick=cb)
        await source.start([])
        await wait_for_calls(cb, 2)
        await source.stop()

    async def test_simulator_ticks_after_failed_step(self, monkeypatch):
        cb = MagicMock()
        source = SimulatorDataSource(PriceCache(), update_interval=0.01, on_tick=cb)
        await source.start(["AAPL"])
        monkeypatch.setattr(source._sim, "step", MagicMock(side_effect=RuntimeError("boom")))
        await wait_for_calls(cb, 3)
        await source.stop()

    async def test_simulator_survives_on_tick_error(self, caplog):
        cb = MagicMock(side_effect=RuntimeError("boom"))
        cache = PriceCache()
        source = SimulatorDataSource(cache, update_interval=0.01, on_tick=cb)
        await source.start(["NVDA"])  # Most volatile: moves on ~96% of steps
        version = cache.version
        await wait_for_calls(cb, 5)
        await source.stop()
        assert "on_tick callback failed" in caplog.text
        assert "Simulator step failed" not in caplog.text
        assert cache.version > version  # Prices kept moving

    def test_factory_passes_on_tick(self, monkeypatch):
        monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
        cb = MagicMock()
        source = create_market_data_source(PriceCache(), on_tick=cb)
        assert source._on_tick is cb
