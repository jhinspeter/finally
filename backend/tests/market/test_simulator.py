"""Tests for GBMSimulator."""

import math
import random

import numpy as np
import pytest

from app.market.seed_prices import SEED_PRICES
from app.market.simulator import GBMSimulator


class TestGBMSimulator:
    """Unit tests for the GBM price simulator."""

    def test_step_returns_all_tickers(self):
        """Test that step() returns prices for all tickers."""
        sim = GBMSimulator(tickers=["AAPL", "GOOGL"])
        result = sim.step()
        assert set(result.keys()) == {"AAPL", "GOOGL"}

    def test_prices_are_positive(self):
        """GBM prices can never go negative (exp() is always positive)."""
        sim = GBMSimulator(tickers=["AAPL"])
        for _ in range(10_000):
            prices = sim.step()
            assert prices["AAPL"] > 0

    def test_initial_prices_match_seeds(self):
        """Test that initial prices match seed prices."""
        sim = GBMSimulator(tickers=["AAPL"])
        # Before any step, price should be the seed price
        assert sim.get_price("AAPL") == SEED_PRICES["AAPL"]

    def test_add_ticker(self):
        """Test adding a ticker dynamically."""
        sim = GBMSimulator(tickers=["AAPL"])
        sim.add_ticker("TSLA")
        result = sim.step()
        assert "TSLA" in result

    def test_remove_ticker(self):
        """Test removing a ticker."""
        sim = GBMSimulator(tickers=["AAPL", "GOOGL"])
        sim.remove_ticker("GOOGL")
        result = sim.step()
        assert "GOOGL" not in result
        assert "AAPL" in result

    def test_add_duplicate_is_noop(self):
        """Test that adding a duplicate ticker is a no-op."""
        sim = GBMSimulator(tickers=["AAPL"])
        sim.add_ticker("AAPL")
        assert sim.get_tickers() == ["AAPL"]

    def test_remove_nonexistent_is_noop(self):
        """Test that removing a non-existent ticker is a no-op."""
        sim = GBMSimulator(tickers=["AAPL"])
        sim.remove_ticker("NOPE")  # Should not raise

    def test_unknown_ticker_seed_price_is_stable(self):
        """An unknown ticker starts at the same price in every process."""
        prices = [GBMSimulator(tickers=[t]).get_price(t) for t in ("PYPL", "PYPL", "ZZZZ")]
        assert prices[0] == prices[1] != prices[2]
        # A fixed value: it must not depend on Python's per-process string hashing
        assert prices[0] == pytest.approx(296.1671)

    def test_unknown_ticker_seed_price_range(self):
        """Unknown tickers start between $50 and $300."""
        sim = GBMSimulator(tickers=["ZZZZ"])
        price = sim.get_price("ZZZZ")
        assert price is not None
        assert 50.0 <= price <= 300.0

    def test_empty_step(self):
        """Test stepping with no tickers."""
        sim = GBMSimulator(tickers=[])
        result = sim.step()
        assert result == {}

    def test_prices_change_over_time(self):
        """After many steps, prices should have drifted from their seeds."""
        sim = GBMSimulator(tickers=["AAPL"])
        initial_price = sim.get_price("AAPL")

        for _ in range(1000):
            sim.step()

        final_price = sim.get_price("AAPL")
        # Price should have changed (extremely unlikely to be exactly the seed)
        assert final_price != initial_price

    def test_cholesky_rebuilds_on_add(self):
        """Test that Cholesky matrix is rebuilt when tickers are added."""
        sim = GBMSimulator(tickers=["AAPL"])
        assert sim._cholesky is None  # Only 1 ticker, no correlation matrix
        sim.add_ticker("GOOGL")
        assert sim._cholesky is not None  # Now 2 tickers, matrix exists

    def test_cholesky_none_with_one_ticker(self):
        """Test that Cholesky is None with only one ticker."""
        sim = GBMSimulator(tickers=["AAPL"])
        assert sim._cholesky is None

    def test_get_price_returns_none_for_unknown(self):
        """Test that get_price returns None for unknown ticker."""
        sim = GBMSimulator(tickers=["AAPL"])
        assert sim.get_price("UNKNOWN") is None

    def test_pairwise_correlation_tech_stocks(self):
        """Test that tech stocks have high correlation."""
        corr = GBMSimulator._pairwise_correlation("AAPL", "GOOGL")
        assert corr == 0.6

    def test_pairwise_correlation_finance_stocks(self):
        """Test that finance stocks have moderate correlation."""
        corr = GBMSimulator._pairwise_correlation("JPM", "V")
        assert corr == 0.5

    def test_pairwise_correlation_tsla(self):
        """Test that TSLA has lower correlation with everything."""
        corr = GBMSimulator._pairwise_correlation("TSLA", "AAPL")
        assert corr == 0.3
        corr = GBMSimulator._pairwise_correlation("TSLA", "JPM")
        assert corr == 0.3

    def test_pairwise_correlation_cross_sector(self):
        """Test cross-sector correlation."""
        corr = GBMSimulator._pairwise_correlation("AAPL", "JPM")
        assert corr == 0.3

    def test_default_dt_is_reasonable(self):
        """Test that default dt is a reasonable small value."""
        assert 0 < GBMSimulator.DEFAULT_DT < 0.0001

    def test_prices_rounded_to_two_decimals(self):
        """Test that prices are rounded to 2 decimal places."""
        sim = GBMSimulator(tickers=["AAPL"])
        for _ in range(100):
            price = sim.step()["AAPL"]
            assert round(price, 2) == price

    def test_full_default_watchlist_correlation(self):
        """The 10 default tickers plus unknown ones give a valid correlation matrix."""
        tickers = list(SEED_PRICES) + ["PYPL", "ZZZZ"]
        sim = GBMSimulator(tickers=tickers)
        corr = sim._cholesky @ sim._cholesky.T
        assert np.allclose(np.diag(corr), 1.0)
        assert math.isclose(corr[0, 1], 0.6)  # AAPL-GOOGL, both tech
        assert set(sim.step()) == set(tickers)

    def test_correlated_moves(self):
        """Tech stocks move together at about the target correlation."""
        np.random.seed(1)
        random.seed(1)
        sim = GBMSimulator(tickers=["AAPL", "MSFT"], event_probability=0)
        log_returns = []
        prev = (sim.get_price("AAPL"), sim.get_price("MSFT"))
        for _ in range(5000):
            sim.step()
            now = (sim.get_price("AAPL"), sim.get_price("MSFT"))
            log_returns.append([math.log(n / p) for n, p in zip(now, prev)])
            prev = now
        rho = np.corrcoef(np.array(log_returns).T)[0, 1]
        assert 0.55 < rho < 0.65

    def test_events_have_no_downward_bias(self, monkeypatch):
        """Shocks are symmetric in log space: an equal up and down move cancel out.

        With (1 + s) then (1 - s), a 4% shock each way would lose 0.16%.
        """
        signs = iter([1, -1])
        monkeypatch.setattr("app.market.simulator.random.uniform", lambda a, b: 0.04)
        monkeypatch.setattr("app.market.simulator.random.choice", lambda seq: next(signs))
        sim = GBMSimulator(tickers=["AAPL"], dt=0, event_probability=1.0)
        up = sim.step()["AAPL"]
        assert math.isclose(up, round(190.0 * math.exp(0.04), 2))
        sim.step()
        assert math.isclose(sim.get_price("AAPL"), 190.0)

    def test_no_events_when_probability_zero(self):
        sim = GBMSimulator(tickers=["AAPL"], dt=0, event_probability=0)
        for _ in range(100):
            sim.step()
        assert sim.get_price("AAPL") == SEED_PRICES["AAPL"]
