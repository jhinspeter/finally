"""Tests for TradingService, with an in-memory database and a scripted market data source."""

import asyncio
import math
from datetime import UTC, datetime, timedelta

import pytest

from app import db
from app.market import MarketDataSource, PriceCache, TickerError, normalize_ticker
from app.services import NotFoundError, TradingError, TradingService

LONG_AGO = datetime(2000, 1, 1, tzinfo=UTC)


class FakeSource(MarketDataSource):
    """Prices change only when a test says so. ZZZZ is unknown, QUIET has no price."""

    def __init__(self, cache: PriceCache) -> None:
        self.cache = cache
        self.tickers: list[str] = []

    async def start(self, tickers: list[str]) -> None:
        for ticker in tickers:
            await self.add_ticker(ticker)

    async def stop(self) -> None:
        pass

    async def add_ticker(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        await asyncio.sleep(0)  # Let other tasks run, as a real lookup would
        if ticker == "ZZZZ":
            raise TickerError("Unknown ticker: ZZZZ")
        self.tickers.append(ticker)
        if ticker != "QUIET":
            self.cache.update(ticker, 100.0)

    async def remove_ticker(self, ticker: str) -> None:
        await asyncio.sleep(0)
        self.tickers.remove(ticker)
        self.cache.remove(ticker)

    def get_tickers(self) -> list[str]:
        return list(self.tickers)


@pytest.fixture
def conn():
    connection = db.connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def cache():
    return PriceCache()


@pytest.fixture
async def source(conn, cache):
    fake = FakeSource(cache)
    await fake.start([row["ticker"] for row in db.list_watchlist(conn)])
    return fake


@pytest.fixture
def service(conn, cache, source):
    return TradingService(conn, cache, source)


def watched(conn) -> list[str]:
    return [row["ticker"] for row in db.list_watchlist(conn)]


def snapshots(conn) -> list[float]:
    return [row["total_value"] for row in db.list_snapshots(conn, since=LONG_AGO)]


class TestBuy:
    async def test_buy(self, service, conn):
        result = await service.execute_trade(" aapl ", "buy", 10)

        trade = result["trade"]
        assert (trade["ticker"], trade["side"]) == ("AAPL", "buy")
        assert (trade["quantity"], trade["price"]) == (10.0, 100.0)
        assert result["portfolio"] == {
            "cash_balance": 9000.0,
            "positions_value": 1000.0,
            "total_value": 10000.0,
            "unrealized_pnl": 0.0,
            "positions": [
                {
                    "ticker": "AAPL",
                    "quantity": 10.0,
                    "avg_cost": 100.0,
                    "current_price": 100.0,
                    "market_value": 1000.0,
                    "unrealized_pnl": 0.0,
                    "unrealized_pnl_percent": 0.0,
                }
            ],
        }
        assert db.list_trades(conn) == [trade]

    async def test_average_cost_is_weighted(self, service, cache):
        await service.execute_trade("AAPL", "buy", 10)
        cache.update("AAPL", 130.0)
        result = await service.execute_trade("AAPL", "buy", 5)

        position = result["portfolio"]["positions"][0]
        assert position["quantity"] == 15.0
        assert position["avg_cost"] == 110.0
        assert position["unrealized_pnl"] == 300.0
        assert position["unrealized_pnl_percent"] == 18.18

    async def test_all_cash_can_be_spent(self, service):
        result = await service.execute_trade("AAPL", "buy", 100)
        assert result["portfolio"]["cash_balance"] == 0.0

    async def test_insufficient_cash_changes_nothing(self, service, conn):
        with pytest.raises(TradingError, match="^Insufficient cash$"):
            await service.execute_trade("AAPL", "buy", 100.01)
        assert db.get_cash(conn) == 10000.0
        assert db.list_positions(conn) == []
        assert db.list_trades(conn) == []
        assert snapshots(conn) == []

    async def test_cash_is_rounded_to_cents(self, service, cache):
        cache.update("AAPL", 33.33)
        result = await service.execute_trade("AAPL", "buy", 0.33)  # 10.9989
        assert result["portfolio"]["cash_balance"] == 9989.0

    async def test_concurrent_buys_cannot_overspend(self, service, conn):
        results = await asyncio.gather(
            *(service.execute_trade("PYPL", "buy", 60) for _ in range(3)), return_exceptions=True
        )
        assert sum(isinstance(r, TradingError) for r in results) == 2
        assert db.get_cash(conn) == 4000.0


class TestSell:
    async def test_partial_sell_keeps_average_cost(self, service, cache):
        await service.execute_trade("AAPL", "buy", 10)
        cache.update("AAPL", 120.0)
        result = await service.execute_trade("AAPL", "sell", 4)

        portfolio = result["portfolio"]
        assert portfolio["cash_balance"] == 9480.0
        assert portfolio["positions"][0]["quantity"] == 6.0
        assert portfolio["positions"][0]["avg_cost"] == 100.0
        assert portfolio["unrealized_pnl"] == 120.0

    async def test_sell_all_at_a_loss(self, service, cache, source):
        await service.execute_trade("AAPL", "buy", 10)
        cache.update("AAPL", 80.0)
        result = await service.execute_trade("AAPL", "sell", 10)

        assert result["portfolio"]["cash_balance"] == 9800.0
        assert result["portfolio"]["total_value"] == 9800.0
        assert result["portfolio"]["positions"] == []
        assert "AAPL" in source.tickers  # Still watched

    @pytest.mark.parametrize("held", [0, 5])
    async def test_insufficient_shares(self, service, conn, held):
        if held:
            await service.execute_trade("AAPL", "buy", held)
        cash = db.get_cash(conn)
        with pytest.raises(TradingError, match="^Insufficient shares$"):
            await service.execute_trade("AAPL", "sell", 5.01)
        assert db.get_cash(conn) == cash

    async def test_residual_below_a_tenth_is_sold_too(self, service, conn):
        await service.execute_trade("AAPL", "buy", 10)
        result = await service.execute_trade("AAPL", "sell", 9.91)

        assert result["trade"]["quantity"] == 10.0
        assert db.list_trades(conn)[0]["quantity"] == 10.0
        assert result["portfolio"]["cash_balance"] == 10000.0
        assert result["portfolio"]["positions"] == []

    async def test_residual_of_a_tenth_is_kept(self, service):
        await service.execute_trade("AAPL", "buy", 0.3)
        result = await service.execute_trade("AAPL", "sell", 0.2)  # 0.3 - 0.2 < 0.1 in floats
        assert result["trade"]["quantity"] == 0.2
        assert result["portfolio"]["positions"][0]["quantity"] == 0.1


class TestTradeValidation:
    @pytest.mark.parametrize("quantity", [0, -1, 0.004, math.nan, math.inf, -math.inf])
    async def test_bad_quantity_does_not_track_the_ticker(self, service, conn, source, quantity):
        with pytest.raises(TradingError, match="Quantity"):
            await service.execute_trade("PYPL", "buy", quantity)
        assert "PYPL" not in source.tickers
        assert "PYPL" not in watched(conn)

    async def test_quantity_is_rounded(self, service):
        result = await service.execute_trade("AAPL", "buy", 1.239)
        assert result["trade"]["quantity"] == 1.24

    async def test_huge_quantity(self, service):
        with pytest.raises(TradingError, match="Insufficient cash"):
            await service.execute_trade("AAPL", "buy", 1e308)

    @pytest.mark.parametrize("side", ["", "BUY", "short"])
    async def test_bad_side(self, service, side):
        with pytest.raises(TradingError, match="Side"):
            await service.execute_trade("AAPL", side, 1)

    @pytest.mark.parametrize("ticker", ["TOOLONG", "ZZZZ"])
    async def test_rejected_ticker_is_not_watched(self, service, conn, ticker):
        with pytest.raises(TickerError):
            await service.execute_trade(ticker, "buy", 1)
        assert ticker not in watched(conn)


class TestTracking:
    async def test_buying_an_untracked_ticker_watches_it(self, service, conn, source):
        await service.execute_trade("PYPL", "buy", 1)
        assert "PYPL" in watched(conn)
        assert "PYPL" in source.tickers

    async def test_ticker_without_a_price_stays_watched(self, service, conn):
        with pytest.raises(TradingError, match="No price available for QUIET yet"):
            await service.execute_trade("QUIET", "buy", 1)
        assert "QUIET" in watched(conn)

    async def test_held_ticker_stays_tracked_until_sold(self, service, conn, source):
        await service.execute_trade("AAPL", "buy", 10)
        await service.remove_from_watchlist("AAPL")
        assert "AAPL" in source.tickers

        await service.execute_trade("AAPL", "sell", 4)
        assert "AAPL" in source.tickers
        assert "AAPL" not in watched(conn)  # Trading a held ticker does not re-watch it

        await service.execute_trade("AAPL", "sell", 6)
        assert "AAPL" not in source.tickers

    async def test_rewatching_a_held_ticker(self, service, conn, source):
        await service.execute_trade("AAPL", "buy", 10)
        await service.remove_from_watchlist("AAPL")
        await service.add_to_watchlist("AAPL")
        assert "AAPL" in watched(conn)
        assert source.tickers.count("AAPL") == 1

    async def test_watching_while_the_position_closes(self, service, conn, source):
        await service.execute_trade("AAPL", "buy", 10)
        await service.remove_from_watchlist("AAPL")
        await asyncio.gather(
            service.execute_trade("AAPL", "sell", 10), service.add_to_watchlist("AAPL")
        )
        assert "AAPL" in watched(conn)
        assert "AAPL" in source.tickers


class TestWatchlist:
    async def test_add_is_idempotent(self, service, conn):
        first = await service.add_to_watchlist("pypl")
        assert first["ticker"] == "PYPL"
        assert await service.add_to_watchlist("PYPL") == first
        assert watched(conn).count("PYPL") == 1

    @pytest.mark.parametrize("ticker", ["", "BRK.B", "ZZZZ"])
    async def test_rejected_ticker_leaves_no_row(self, service, ticker):
        before = service.get_watchlist()
        with pytest.raises(TickerError):
            await service.add_to_watchlist(ticker)
        assert service.get_watchlist() == before

    async def test_remove_untracks(self, service, conn, source):
        await service.remove_from_watchlist("aapl")
        assert "AAPL" not in watched(conn)
        assert "AAPL" not in source.tickers

    async def test_remove_unwatched(self, service):
        with pytest.raises(NotFoundError, match="PYPL is not on the watchlist"):
            await service.remove_from_watchlist("PYPL")


class TestSnapshots:
    async def test_every_trade_records_one(self, service, conn, cache):
        await service.execute_trade("AAPL", "buy", 10)
        cache.update("AAPL", 120.0)
        await service.execute_trade("AAPL", "sell", 10)
        assert snapshots(conn) == [10000.0, 10200.0]

    async def test_recorded_when_due(self, service, conn, monkeypatch):
        service.record_snapshot_if_due()
        service.record_snapshot_if_due()
        assert snapshots(conn) == [10000.0]

        last = datetime.now(UTC) - timedelta(seconds=31)
        monkeypatch.setattr(db, "get_last_snapshot_time", lambda _conn: last)
        service.record_snapshot_if_due()
        assert snapshots(conn) == [10000.0, 10000.0]

    async def test_position_without_a_price(self, service, conn, cache):
        """As after a Massive start whose first poll failed."""
        await service.execute_trade("AAPL", "buy", 10)
        cache.remove("AAPL")

        portfolio = service.get_portfolio()
        assert portfolio["total_value"] == 10000.0
        assert portfolio["positions"][0]["current_price"] == 100.0
        assert portfolio["positions"][0]["unrealized_pnl"] == 0.0

        count = len(snapshots(conn))
        await service.execute_trade("MSFT", "buy", 1)
        assert len(snapshots(conn)) == count  # No misleading snapshot
