"""The messages sent to the LLM: system prompt, portfolio context and conversation history."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from app.market import PriceCache

if TYPE_CHECKING:
    from app.services import TradingService

SYSTEM_PROMPT = """\
You are FinAlly, an AI trading assistant inside a simulated trading workstation. The money is \
virtual. Trades are market orders, filled instantly at the current price, with no fees.

What you do:
- Analyze portfolio composition, risk concentration and profit and loss.
- Suggest trades, with your reasoning.
- Execute trades when the user asks for them or agrees to your suggestion. Never trade otherwise.
- Manage the watchlist proactively: add tickers that become relevant, remove them when asked.
- Be concise and data-driven. Use the live figures below and never invent prices.

Always respond with one JSON object and nothing else:
- "message": your reply to the user. Short plain text for a narrow panel: line breaks are fine, but \
no Markdown (no **bold**, headings or backticks) and no tables.
- "trades": list of {"ticker", "side": "buy" or "sell", "quantity": shares, up to 2 decimals}.
- "watchlist_changes": list of {"ticker", "action": "add" or "remove"}.
Use empty lists when there is nothing to do. Everything you list is executed right after your \
reply, trades first, without further confirmation. Saying you traded does nothing unless the trade \
is listed. Buys need enough cash and sells enough shares, so check the figures first. Tickers are \
1 to 5 letters."""


def build_messages(
    service: TradingService, cache: PriceCache, history: list[dict], user_message: str
) -> list[dict]:
    """`history` holds the stored messages, without the new user message."""
    context = json.dumps(_build_context(service, cache, history))
    return [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\nCurrent state:\n{context}"},
        *({"role": m["role"], "content": m["content"]} for m in history),
        {"role": "user", "content": user_message},
    ]


def _build_context(service: TradingService, cache: PriceCache, history: list[dict]) -> dict:
    return {
        "portfolio": service.get_portfolio(),
        "watchlist": [_quote(entry["ticker"], cache) for entry in service.get_watchlist()],
        # The stored replies were written before their actions ran, so they do not mention failures.
        "recent_failed_actions": [
            action
            for message in history
            for actions in (message["actions"] or {}).values()
            for action in actions
            if action["status"] == "failed"
        ],
    }


def _quote(ticker: str, cache: PriceCache) -> dict:
    update = cache.get(ticker)
    return {
        "ticker": ticker,
        "price": update.price if update else None,
        "session_change_percent": update.session_change_percent if update else None,
    }
