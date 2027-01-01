"""FastAPI application: wires the database, market data, services and routes together.

Run from backend/:
    uv run uvicorn app.main:app --port 8000 --timeout-graceful-shutdown 2
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from app import db
from app.chat import create_chat_router, preload_llm
from app.market import PriceCache, create_market_data_source, create_stream_router
from app.routes import (
    create_health_router,
    create_portfolio_router,
    create_watchlist_router,
    register_error_handlers,
)
from app.services import TradingService

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# The Docker image has the frontend in backend/static; locally it is the build output
STATIC_DIRS = (PROJECT_ROOT / "backend" / "static", PROJECT_ROOT / "frontend" / "out")

load_dotenv(PROJECT_ROOT / ".env")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the database, start the prices and add the routes that need them."""
    conn = db.connect()
    try:
        cache = PriceCache()
        # The source calls the service and the service calls the source. The
        # lambda looks `service` up when called, which is only after start().
        source = create_market_data_source(cache, on_tick=lambda: service.record_snapshot_if_due())
        service = TradingService(conn, cache, source)

        tracked = [row["ticker"] for row in db.list_watchlist(conn) + db.list_positions(conn)]
        try:
            await source.start(tracked)
            preload_llm()
            app.include_router(create_stream_router(cache))
            app.include_router(create_portfolio_router(conn, service))
            app.include_router(create_watchlist_router(service))
            app.include_router(create_chat_router(conn, service, cache))
            _add_fallback_routes(app)
            yield
        finally:
            await source.stop()
    finally:
        conn.close()


def _add_fallback_routes(app: FastAPI) -> None:
    """Routes that match everything, so they must be added last."""

    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    async def unknown_api_path(path: str) -> None:
        # Otherwise the static files would answer with the frontend's HTML 404 page
        raise HTTPException(status_code=404, detail="Not Found")

    static_dir = next((path for path in STATIC_DIRS if path.is_dir()), None)
    if static_dir:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")


def create_app() -> FastAPI:
    """A new app. Its lifespan adds routes, so run each app only once."""
    app = FastAPI(title="FinAlly", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(create_health_router())
    return app


app = create_app()
