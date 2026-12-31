"""SSE streaming endpoint for live price updates."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from .cache import PriceCache

logger = logging.getLogger(__name__)

# A comment line keeps idle connections open through proxies that time out
# silent streams (Massive mode can go quiet for a long time).
HEARTBEAT = ": ping\n\n"


def create_stream_router(price_cache: PriceCache) -> APIRouter:
    """Create the SSE streaming router with a reference to the price cache.

    This factory pattern lets us inject the PriceCache without globals. Each
    call returns a new router.
    """
    router = APIRouter(prefix="/api/stream", tags=["streaming"])

    @router.get("/prices")
    async def stream_prices(request: Request) -> StreamingResponse:
        """SSE endpoint for live price updates.

        Checks for changes every ~500ms and sends all tracked tickers when any
        price changed. The client connects with EventSource and receives events
        in the format:

            data: {"AAPL": {"ticker": "AAPL", "price": 190.50, ...}, ...}

        Includes a retry directive so the browser auto-reconnects on
        disconnection (EventSource built-in behavior).
        """
        return StreamingResponse(
            _generate_events(price_cache, request),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",  # Disable nginx buffering if proxied
            },
        )

    return router


async def _generate_events(
    price_cache: PriceCache,
    request: Request,
    interval: float = 0.5,
    heartbeat_interval: float = 15.0,
) -> AsyncGenerator[str, None]:
    """Async generator that yields SSE-formatted price events.

    Checks the cache every `interval` seconds and sends all tracked tickers if
    anything changed since the last event (an empty object once the last ticker
    is removed). Sends a heartbeat comment after `heartbeat_interval` seconds of
    silence. Stops when the client disconnects.

    An open stream would keep uvicorn's graceful shutdown waiting forever, so
    run uvicorn with --timeout-graceful-shutdown (see backend/CLAUDE.md).
    """
    # Tell the client to retry after 1 second if the connection drops
    yield "retry: 1000\n\n"

    last_version = -1
    last_sent = time.monotonic()
    client_ip = request.client.host if request.client else "unknown"
    logger.info("SSE client connected: %s", client_ip)

    try:
        while not await request.is_disconnected():
            current_version = price_cache.version
            if current_version != last_version:
                last_version = current_version
                data = {ticker: u.to_dict() for ticker, u in price_cache.get_all().items()}
                yield f"data: {json.dumps(data)}\n\n"
                last_sent = time.monotonic()
            elif time.monotonic() - last_sent >= heartbeat_interval:
                yield HEARTBEAT
                last_sent = time.monotonic()

            await asyncio.sleep(interval)
    finally:
        logger.info("SSE client disconnected: %s", client_ip)
