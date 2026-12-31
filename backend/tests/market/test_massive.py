"""Tests for MassiveDataSource, run against a local fake of the Massive API.

The real RESTClient is used, so a wrong URL or field name fails the tests.
"""

import asyncio
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
from massive import RESTClient

from app.market.cache import PriceCache
from app.market.massive_client import NO_SNAPSHOT_ACCESS, MassiveDataSource
from app.market.tickers import TickerError

SNAPSHOT_PATH = "/v2/snapshot/locale/us/markets/stocks/tickers"
PREV_PATH = re.compile(r"/v2/aggs/ticker/([A-Z]+)/prev")
ERROR_STATUS = {401: "ERROR", 403: "NOT_AUTHORIZED", 429: "ERROR", 500: "ERROR"}


class FakeMassive:
    """Serves self.snapshots and self.prev_day in the API's raw JSON format."""

    def __init__(self) -> None:
        self.snapshots: dict[str, dict] = {}
        self.prev_day: set[str] = set()  # Tickers with a previous-day bar
        self.status = 200
        self.requests = 0
        self.gate = threading.Event()  # Clear it to hold responses in flight
        self.gate.set()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlparse(self.path)
                fake.requests += 1
                fake.gate.wait(5)
                status, body = fake.status, {"status": ERROR_STATUS.get(fake.status, "ERROR")}
                if status == 200 and url.path == SNAPSHOT_PATH:
                    wanted = parse_qs(url.query)["tickers"][0].split(",")
                    found = [
                        {"ticker": t, **fake.snapshots[t]} for t in wanted if t in fake.snapshots
                    ]
                    body = {"status": "OK", "tickers": found}
                elif status == 200 and (prev := PREV_PATH.fullmatch(url.path)):
                    ticker = prev.group(1)
                    bars = [{"T": ticker, "c": 60.0, "t": 1766448000000}]
                    body = {"status": "OK", "results": bars if ticker in fake.prev_day else []}
                elif status == 200:
                    status = 404
                body = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()


def trade(price: float) -> dict:
    return {"lastTrade": {"p": price, "s": 100, "t": 1766491200512000000, "x": 4}}


@pytest.fixture
def api():
    fake = FakeMassive()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def cache():
    return PriceCache()


@pytest.fixture
async def source(api, cache):
    source = MassiveDataSource(api_key="test-key", price_cache=cache, poll_interval=60.0)
    source._client = RESTClient(api_key="test-key", base=api.url, retries=0)
    yield source
    await source.stop()


async def test_start_fills_cache(api, cache, source):
    api.snapshots = {"AAPL": trade(190.50), "GOOGL": trade(175.25)}
    await source.start(["AAPL", "GOOGL"])
    assert cache.get_price("AAPL") == 190.50
    assert cache.get_price("GOOGL") == 175.25
    assert api.requests == 1


@pytest.mark.parametrize(
    "snapshot, expected",
    [
        ({**trade(10.0), "min": {"c": 11.0}, "day": {"c": 12.0}, "prevDay": {"c": 13.0}}, 10.0),
        ({"min": {"c": 11.0}, "day": {"c": 12.0}, "prevDay": {"c": 13.0}}, 11.0),
        ({"min": {"c": 0}, "day": {"c": 0}, "prevDay": {"c": 13.0}}, 13.0),
        ({"min": {"c": 0}, "day": {"c": 0}}, None),
    ],
)
async def test_price_fallbacks(api, cache, source, snapshot, expected):
    api.snapshots = {"AAPL": snapshot, "GOOGL": trade(175.25)}
    await source.start(["AAPL", "GOOGL"])
    assert cache.get_price("AAPL") == expected
    assert cache.get_price("GOOGL") == 175.25


@pytest.mark.parametrize("status", [401, 403, 429, 500])
async def test_failed_poll_keeps_last_prices(api, cache, source, status):
    api.snapshots = {"AAPL": trade(190.50)}
    await source.start(["AAPL"])
    api.status = status
    await source._poll_once()
    assert cache.get_price("AAPL") == 190.50
    assert api.requests == 2  # No client-side retries


async def test_no_request_without_tickers(api, source):
    await source.start([])
    assert api.requests == 0


async def test_add_ticker_has_price_immediately(api, cache, source):
    api.snapshots = {"PYPL": trade(65.0)}
    await source.start([])
    await source.add_ticker("PYPL")
    assert source.get_tickers() == ["PYPL"]
    assert cache.get_price("PYPL") == 65.0


async def test_add_unknown_ticker_rejected(api, source):
    await source.start([])
    with pytest.raises(TickerError, match="Unknown ticker: XYZQ"):
        await source.add_ticker("XYZQ")
    assert source.get_tickers() == []
    assert api.requests == 2  # Snapshot, then previous-day bar


async def test_quiet_ticker_accepted_via_previous_day(api, cache, source):
    """After the nightly reset a real ticker can be missing from the snapshot."""
    api.prev_day = {"PYPL"}
    await source.start([])
    await source.add_ticker("PYPL")
    assert source.get_tickers() == ["PYPL"]
    assert cache.get_price("PYPL") is None  # No price until it trades


async def test_free_plan_reported_once(api, cache, source, caplog):
    api.status = 403
    await source.start(["AAPL"])
    await source._poll_once()
    await source._poll_once()
    assert caplog.text.count(NO_SNAPSHOT_ACCESS) == 1
    assert "AAPL" not in cache
    with pytest.raises(TickerError, match="market data is unavailable"):
        await source.add_ticker("PYPL")


async def test_remove_during_add_wins(api, source):
    api.snapshots = {"PYPL": trade(65.0)}
    await source.start([])
    api.gate.clear()
    add = asyncio.create_task(source.add_ticker("PYPL"))
    while api.requests < 1:
        await asyncio.sleep(0.01)
    remove = asyncio.create_task(source.remove_ticker("PYPL"))
    await asyncio.sleep(0.05)
    api.gate.set()
    await asyncio.gather(add, remove)
    assert source.get_tickers() == []


async def test_add_ticker_during_outage_rejected(api, source):
    await source.start([])
    api.status = 429
    with pytest.raises(TickerError, match="Could not verify PYPL"):
        await source.add_ticker("PYPL")
    assert source.get_tickers() == []


async def test_ticker_removed_during_poll_stays_removed(api, cache, source):
    api.snapshots = {"AAPL": trade(190.50)}
    await source.start(["AAPL"])
    api.gate.clear()
    poll = asyncio.create_task(source._poll_once())
    while api.requests < 2:
        await asyncio.sleep(0.01)
    await source.remove_ticker("AAPL")
    api.gate.set()
    await poll
    assert "AAPL" not in cache


async def test_poll_loop_updates_and_ticks(api, cache, source):
    ticks = []
    source._interval = 0.01
    source._on_tick = lambda: ticks.append(cache.get_price("AAPL"))
    api.snapshots = {"AAPL": trade(190.00)}
    await source.start(["AAPL"])
    api.snapshots = {"AAPL": trade(191.00)}
    async with asyncio.timeout(5):
        while 191.00 not in ticks:
            await asyncio.sleep(0.01)
    assert ticks[0] == 190.00
    assert cache.get("AAPL").open_price == 190.00


async def test_stop_is_idempotent(source):
    await source.start([])
    await source.stop()
    await source.stop()
    assert source._task is None


async def test_failed_poll_still_ticks(api, source):
    """Portfolio snapshots keep coming during an outage (from the last prices)."""
    ticks = []
    source._on_tick = lambda: ticks.append(1)
    api.snapshots = {"AAPL": trade(190.00)}
    await source.start(["AAPL"])
    api.status = 500
    await source._poll_once()
    assert ticks == [1, 1]


async def test_ticks_without_tickers(api, source):
    ticks = []
    source._on_tick = lambda: ticks.append(1)
    await source.start([])
    await source._poll_once()
    assert ticks == [1, 1]
    assert api.requests == 0


async def test_on_tick_error_does_not_stop_poller(api, cache, source, caplog):
    source._interval = 0.01
    source._on_tick = lambda: 1 / 0
    api.snapshots = {"AAPL": trade(190.00)}
    await source.start(["AAPL"])
    api.snapshots = {"AAPL": trade(191.00)}
    async with asyncio.timeout(5):
        while cache.get_price("AAPL") != 191.00:
            await asyncio.sleep(0.01)
    assert "on_tick callback failed" in caplog.text
    assert "Massive poll failed" not in caplog.text


async def test_add_and_remove_normalize(api, source):
    api.snapshots = {"PYPL": trade(65.0)}
    await source.start([])
    await source.add_ticker(" pypl ")
    assert source.get_tickers() == ["PYPL"]
    await source.remove_ticker("pypl")
    assert source.get_tickers() == []


async def test_start_normalizes_and_skips_invalid(api, cache, source):
    api.snapshots = {"AAPL": trade(190.50)}
    await source.start([" aapl ", "AAPL", "BRK.B"])
    assert source.get_tickers() == ["AAPL"]
    assert cache.get_price("AAPL") == 190.50


async def test_remove_invalid_is_noop(source):
    await source.start([])
    await source.remove_ticker("BRK.B")
    assert source.get_tickers() == []


async def test_invalid_format_makes_no_request(api, source):
    await source.start([])
    with pytest.raises(TickerError, match="Invalid ticker"):
        await source.add_ticker("BRK.B")
    assert api.requests == 0
