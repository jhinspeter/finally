"""Tests for open_price / session_change_percent and the on_tick callback."""

import asyncio
from unittest.mock import MagicMock, patch

from app.market.cache import PriceCache
from app.market.factory import create_market_data_source
from app.market.massive_client import MassiveDataSource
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

    def test_model_defaults_without_open(self):
        u = PriceUpdate(ticker="X", price=11.0, previous_price=10.0)
        assert u.session_open == 10.0
        assert u.session_change_percent == 10.0

    def test_zero_open_is_safe(self):
        u = PriceUpdate(ticker="X", price=1.0, previous_price=0.0, open_price=0.0)
        assert u.session_change_percent == 0.0


class TestOnTick:
    async def test_simulator_calls_on_tick(self):
        cb = MagicMock()
        source = SimulatorDataSource(PriceCache(), update_interval=0.01, on_tick=cb)
        await source.start(["AAPL", "GOOGL"])
        await asyncio.sleep(0.1)
        await source.stop()
        assert cb.call_count >= 2

    async def test_simulator_survives_on_tick_error(self):
        cb = MagicMock(side_effect=RuntimeError("boom"))
        source = SimulatorDataSource(PriceCache(), update_interval=0.01, on_tick=cb)
        await source.start(["AAPL"])
        await asyncio.sleep(0.1)
        await source.stop()
        assert cb.call_count >= 2

    async def test_massive_calls_on_tick_after_poll(self):
        cb = MagicMock()
        cache = PriceCache()
        source = MassiveDataSource("key", cache, poll_interval=60, on_tick=cb)
        source._client = MagicMock()
        source._tickers = ["AAPL"]
        snap = MagicMock(ticker="AAPL")
        snap.last_trade.price = 190.5
        snap.last_trade.timestamp = 1_700_000_000_000
        with patch.object(source, "_fetch_snapshots", return_value=[snap]):
            await source._poll_once()
        cb.assert_called_once()
        assert cache.get("AAPL").open_price == 190.5

    def test_factory_passes_on_tick(self, monkeypatch):
        monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
        cb = MagicMock()
        source = create_market_data_source(PriceCache(), on_tick=cb)
        assert source._on_tick is cb
