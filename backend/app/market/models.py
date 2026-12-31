"""Data models for market data."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


def _percent(price: float, base: float) -> float:
    """Percentage change from base to price, 0.0 if base is 0."""
    if base == 0:
        return 0.0
    return round((price - base) / base * 100, 4)


@dataclass(frozen=True, slots=True)
class PriceUpdate:
    """Immutable snapshot of a single ticker's price at a point in time."""

    ticker: str
    price: float
    previous_price: float
    # Session open: the first price recorded since the ticker started being tracked.
    # Required on purpose: forgetting it should fail, not show a plausible 0%.
    open_price: float
    timestamp: float = field(default_factory=time.time)  # Unix seconds

    @property
    def change(self) -> float:
        """Absolute price change from previous update."""
        return round(self.price - self.previous_price, 4)

    @property
    def change_percent(self) -> float:
        """Percentage change from previous update."""
        return _percent(self.price, self.previous_price)

    @property
    def session_change_percent(self) -> float:
        """Percentage change versus the session open price."""
        return _percent(self.price, self.open_price)

    @property
    def direction(self) -> str:
        """'up', 'down', or 'flat'."""
        if self.price > self.previous_price:
            return "up"
        elif self.price < self.previous_price:
            return "down"
        return "flat"

    def to_dict(self) -> dict:
        """Serialize for JSON / SSE transmission."""
        return {
            "ticker": self.ticker,
            "price": self.price,
            "previous_price": self.previous_price,
            "open_price": self.open_price,
            "timestamp": self.timestamp,
            "change": self.change,
            "change_percent": self.change_percent,
            "session_change_percent": self.session_change_percent,
            "direction": self.direction,
        }
