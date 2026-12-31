"""Ticker symbol validation."""

from __future__ import annotations

import re

_TICKER_RE = re.compile(r"[A-Z]{1,5}")


class TickerError(ValueError):
    """A ticker cannot be tracked. The message is safe to show to the user."""


def normalize_ticker(raw: str) -> str:
    """Trim and uppercase a symbol. Raises TickerError if it is not 1-5 letters."""
    ticker = raw.strip().upper()
    if not _TICKER_RE.fullmatch(ticker):
        raise TickerError(f"Invalid ticker: {raw}")
    return ticker
