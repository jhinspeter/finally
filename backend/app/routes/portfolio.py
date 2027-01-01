"""Portfolio, trade execution and history endpoints."""

import sqlite3
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel

from app import db
from app.services import TradingService

HISTORY_WINDOW = timedelta(hours=1)


class TradeRequest(BaseModel):
    ticker: str
    side: str
    quantity: float


def create_portfolio_router(conn: sqlite3.Connection, service: TradingService) -> APIRouter:
    router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])

    @router.get("")
    async def get_portfolio() -> dict:
        return service.get_portfolio()

    @router.post("/trade")
    async def trade(body: TradeRequest) -> dict:
        return await service.execute_trade(body.ticker, body.side, body.quantity)

    @router.get("/history")
    async def get_history() -> list[dict]:
        return db.list_snapshots(conn, since=datetime.now(UTC) - HISTORY_WINDOW)

    @router.get("/trades")
    async def get_trades() -> list[dict]:
        return db.list_trades(conn)

    return router
