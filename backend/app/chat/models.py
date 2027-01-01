"""Structured output of the LLM, and its parsing."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError


class TradeRequest(BaseModel):
    ticker: str
    side: Literal["buy", "sell"]
    quantity: float = Field(allow_inf_nan=False)


class WatchlistChange(BaseModel):
    ticker: str
    action: Literal["add", "remove"]


# The response format sent to the LLM. It has no docstring because that would be sent too. The lists
# have no default because strict structured outputs want every field listed as required;
# `parse_reply` still accepts replies that leave them out.
class ChatReply(BaseModel):
    message: str
    trades: list[TradeRequest]
    watchlist_changes: list[WatchlistChange]


@dataclass
class ParsedReply:
    """A usable reply. Actions that do not match the schema are kept as raw values, so that each
    one can be reported as failed without losing the others."""

    message: str
    trades: list[TradeRequest | Any] = field(default_factory=list)
    watchlist_changes: list[WatchlistChange | Any] = field(default_factory=list)


def parse_reply(content: str | None) -> ParsedReply:
    """Parse the LLM's JSON. Raises ValueError if there is no usable message or action list."""
    data = json.loads(content or "")
    if not isinstance(data, dict):
        raise ValueError("Reply is not a JSON object")
    message = data.get("message")
    if not isinstance(message, str) or not message.strip():
        raise ValueError("Reply has no message")
    return ParsedReply(
        message=message,
        trades=_parse_actions(data, "trades", TradeRequest),
        watchlist_changes=_parse_actions(data, "watchlist_changes", WatchlistChange),
    )


def _parse_actions(data: dict, key: str, model: type[BaseModel]) -> list[Any]:
    items = data.get(key) or []
    if not isinstance(items, list):
        raise ValueError(f"{key} is not a list")
    return [_parse_action(item, model) for item in items]


def _parse_action(item: Any, model: type[BaseModel]) -> Any:
    try:
        return model.model_validate(item)
    except ValidationError:
        return item
