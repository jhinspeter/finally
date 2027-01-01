"""Watchlist endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.services import TradingService


class WatchlistRequest(BaseModel):
    ticker: str


def create_watchlist_router(service: TradingService) -> APIRouter:
    router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])

    @router.get("")
    async def get_watchlist() -> list[dict]:
        return service.get_watchlist()

    @router.post("")
    async def add_ticker(body: WatchlistRequest) -> dict:
        return await service.add_to_watchlist(body.ticker)

    @router.delete("/{ticker}", status_code=204)
    async def remove_ticker(ticker: str) -> None:
        await service.remove_from_watchlist(ticker)

    return router
