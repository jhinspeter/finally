"""Tests for the SSE router and event generator.

The generator is driven directly: an endless streaming response does not suit
an HTTP test client.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.responses import StreamingResponse

from app.market.cache import PriceCache
from app.market.stream import HEARTBEAT, _generate_events, create_stream_router


class FakeRequest:
    """Stands in for a Starlette Request. Disconnects once `connected` is cleared."""

    client = SimpleNamespace(host="test")

    def __init__(self) -> None:
        self.connected = True

    async def is_disconnected(self) -> bool:
        return not self.connected


def payload(event: str) -> dict:
    assert event.startswith("data: ") and event.endswith("\n\n")
    return json.loads(event.removeprefix("data: "))


@pytest.fixture
def cache():
    return PriceCache()


async def test_sends_retry_then_all_tickers(cache):
    cache.update("AAPL", 190.00)
    cache.update("GOOGL", 175.00)
    events = _generate_events(cache, FakeRequest(), interval=0.01)

    assert await anext(events) == "retry: 1000\n\n"
    data = payload(await anext(events))
    assert set(data) == {"AAPL", "GOOGL"}
    assert data["AAPL"]["open_price"] == 190.00
    assert data["AAPL"]["session_change_percent"] == 0.0
    await events.aclose()


async def test_silent_until_a_price_changes(cache):
    cache.update("AAPL", 190.00)
    events = _generate_events(cache, FakeRequest(), interval=0.01)
    await anext(events)
    await anext(events)

    pending = asyncio.ensure_future(anext(events))
    cache.update("AAPL", 190.00)  # Same price: no event
    await asyncio.sleep(0.05)
    assert not pending.done()

    cache.update("AAPL", 191.00)
    data = payload(await pending)
    assert data["AAPL"]["direction"] == "up"
    assert data["AAPL"]["previous_price"] == 190.00
    await events.aclose()


async def test_empty_event_after_last_ticker_removed(cache):
    cache.update("AAPL", 190.00)
    events = _generate_events(cache, FakeRequest(), interval=0.01)
    await anext(events)
    await anext(events)

    cache.remove("AAPL")
    assert payload(await anext(events)) == {}
    await events.aclose()


async def test_heartbeat_when_idle(cache):
    cache.update("AAPL", 190.00)
    events = _generate_events(cache, FakeRequest(), interval=0.01, heartbeat_interval=0.05)
    await anext(events)
    await anext(events)

    async with asyncio.timeout(1):
        assert await anext(events) == HEARTBEAT
    await events.aclose()


async def test_stops_when_client_disconnects(cache):
    request = FakeRequest()
    events = _generate_events(cache, request, interval=0.01)
    await anext(events)
    await anext(events)  # Empty initial state

    request.connected = False
    with pytest.raises(StopAsyncIteration):
        async with asyncio.timeout(1):
            await anext(events)


async def test_cancellation_propagates(cache):
    """The generator must not swallow CancelledError (it would hide a shutdown)."""
    events = _generate_events(cache, FakeRequest(), interval=10)
    await anext(events)
    await anext(events)

    task = asyncio.ensure_future(anext(events))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def test_each_router_is_independent():
    first = create_stream_router(PriceCache())
    second = create_stream_router(PriceCache())
    assert first is not second
    assert [route.path for route in second.routes] == ["/api/stream/prices"]


async def test_endpoint_returns_event_stream(cache):
    router = create_stream_router(cache)
    response = await router.routes[0].endpoint(FakeRequest())
    assert isinstance(response, StreamingResponse)
    assert response.media_type == "text/event-stream"
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
