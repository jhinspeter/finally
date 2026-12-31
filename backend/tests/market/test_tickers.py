"""Tests for ticker validation."""

import pytest

from app.market.tickers import TickerError, normalize_ticker


@pytest.mark.parametrize("raw", ["AAPL", "aapl", "  AaPl \n"])
def test_normalizes(raw):
    assert normalize_ticker(raw) == "AAPL"


@pytest.mark.parametrize("raw", ["", "   ", "TOOLONG", "BRK.B", "123", "A B", "ÄÖ"])
def test_rejects_invalid(raw):
    with pytest.raises(TickerError, match="Invalid ticker"):
        normalize_ticker(raw)
