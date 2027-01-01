"""Executes the actions of a reply. A failed action never stops the others."""

from __future__ import annotations

import logging
from collections.abc import Awaitable
from typing import Any

from app.market import TickerError
from app.services import NotFoundError, TradingError, TradingService

from .models import ParsedReply, TradeRequest, WatchlistChange

logger = logging.getLogger(__name__)


async def execute_actions(service: TradingService, reply: ParsedReply) -> dict[str, list[dict]]:
    """Run trades, then watchlist changes, in order. Returns the `actions` of the API message."""
    return {
        "trades": [await _trade(service, trade) for trade in reply.trades],
        "watchlist_changes": [
            await _change_watchlist(service, change) for change in reply.watchlist_changes
        ],
    }


async def _trade(service: TradingService, request: TradeRequest | Any) -> dict:
    if not isinstance(request, TradeRequest):
        return _malformed(request, "side") | {"quantity": 0, "error": "Invalid trade request"}
    result = {
        "ticker": request.ticker.strip().upper(),
        "side": request.side,
        "quantity": request.quantity,
    }

    async def run() -> dict:
        outcome = await service.execute_trade(request.ticker, request.side, request.quantity)
        trade = outcome["trade"]
        return {"quantity": trade["quantity"], "price": trade["price"]}

    return result | await _attempt(run())


async def _change_watchlist(service: TradingService, change: WatchlistChange | Any) -> dict:
    if not isinstance(change, WatchlistChange):
        return _malformed(change, "action") | {"error": "Invalid watchlist change"}
    result = {"ticker": change.ticker.strip().upper(), "action": change.action}

    async def run() -> dict:
        if change.action == "add":
            await service.add_to_watchlist(change.ticker)
        else:
            await service.remove_from_watchlist(change.ticker)
        return {}

    return result | await _attempt(run())


async def _attempt(action: Awaitable[dict]) -> dict:
    """Await an action and return its status, with its details or its error."""
    try:
        return {"status": "executed"} | await action
    except (TradingError, TickerError, NotFoundError) as exc:
        return {"status": "failed", "error": str(exc)}
    except Exception:
        logger.exception("Unexpected error in a chat action")
        return {"status": "failed", "error": "Something went wrong, please try again"}


def _malformed(raw: Any, kind: str) -> dict:
    """Describe an action that does not match the schema, as far as it can be read."""
    raw = raw if isinstance(raw, dict) else {}
    return {
        "ticker": str(raw.get("ticker", "?")),
        kind: str(raw.get(kind, "?")),
        "status": "failed",
    }
