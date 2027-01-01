"""API tests against the real app: simulator prices and a temporary database."""

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def static_dir(tmp_path):
    path = tmp_path / "static"
    path.mkdir()
    (path / "index.html").write_text("<h1>FinAlly</h1>")
    (path / "404.html").write_text("<h1>Lost</h1>")
    return path


@pytest.fixture
def make_client(tmp_path, static_dir, monkeypatch):
    """Starts the app. Every call is a restart on the same database."""
    monkeypatch.setenv("FINALLY_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(main, "STATIC_DIRS", (tmp_path / "missing", static_dir))
    return lambda: TestClient(main.create_app())


@pytest.fixture
def client(make_client):
    with make_client() as test_client:
        yield test_client


def trade(client, ticker="AAPL", side="buy", quantity=10):
    return client.post(
        "/api/portfolio/trade", json={"ticker": ticker, "side": side, "quantity": quantity}
    )


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


class TestPortfolio:
    def test_fresh_portfolio(self, client):
        assert client.get("/api/portfolio").json() == {
            "cash_balance": 10000.0,
            "positions_value": 0,
            "total_value": 10000.0,
            "unrealized_pnl": 0,
            "positions": [],
        }

    def test_buy_then_sell(self, client):
        response = trade(client)
        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"trade", "portfolio"}
        assert set(body["trade"]) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
        assert body["portfolio"]["cash_balance"] == pytest.approx(
            10000 - 10 * body["trade"]["price"]
        )
        position = client.get("/api/portfolio").json()["positions"][0]
        assert set(position) == {
            "ticker",
            "quantity",
            "avg_cost",
            "current_price",
            "market_value",
            "unrealized_pnl",
            "unrealized_pnl_percent",
        }

        assert trade(client, side="sell").json()["portfolio"]["positions"] == []
        assert [t["side"] for t in client.get("/api/portfolio/trades").json()] == ["sell", "buy"]

    def test_history(self, client):
        trade(client)
        history = client.get("/api/portfolio/history").json()
        assert history
        assert set(history[0]) == {"total_value", "recorded_at"}

    @pytest.mark.parametrize(
        ("order", "detail"),
        [
            ({"quantity": 1000}, "Insufficient cash"),
            ({"side": "sell"}, "Insufficient shares"),
            ({"side": "hold"}, "Side must be 'buy' or 'sell'"),
            ({"quantity": 0}, "Quantity must be at least 0.01"),
            ({"ticker": "123"}, "Invalid ticker: 123"),
        ],
    )
    def test_rejected_trade(self, client, order, detail):
        response = trade(client, **order)
        assert response.status_code == 400
        assert response.json() == {"detail": detail}

    def test_nan_quantity(self, client):
        response = client.post(
            "/api/portfolio/trade", content='{"ticker": "AAPL", "side": "buy", "quantity": NaN}'
        )
        assert response.status_code == 400

    def test_malformed_request(self, client):
        assert client.post("/api/portfolio/trade", json={"ticker": "AAPL"}).status_code == 422


class TestWatchlist:
    def test_default_watchlist(self, client):
        entries = client.get("/api/watchlist").json()
        assert len(entries) == 10
        assert entries[0]["ticker"] == "AAPL"
        assert set(entries[0]) == {"ticker", "added_at"}

    def test_add_and_remove(self, client):
        added = client.post("/api/watchlist", json={"ticker": "pypl"})
        assert added.status_code == 200
        assert added.json()["ticker"] == "PYPL"
        assert client.post("/api/watchlist", json={"ticker": "PYPL"}).json() == added.json()

        removed = client.delete("/api/watchlist/PYPL")
        assert removed.status_code == 204
        assert removed.content == b""
        response = client.delete("/api/watchlist/PYPL")
        assert response.status_code == 404
        assert response.json() == {"detail": "PYPL is not on the watchlist"}

    def test_invalid_ticker(self, client):
        response = client.post("/api/watchlist", json={"ticker": "BRK.B"})
        assert response.status_code == 400
        assert response.json() == {"detail": "Invalid ticker: BRK.B"}


class TestApp:
    def test_static_frontend(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert "FinAlly" in response.text
        assert client.get("/nope").status_code == 404

    @pytest.mark.parametrize("method", ["GET", "POST", "DELETE"])
    def test_unknown_api_path_is_json(self, client, method):
        response = client.request(method, "/api/nope")
        assert response.status_code == 404
        assert response.json() == {"detail": "Not Found"}

    def test_runs_without_a_frontend(self, make_client, monkeypatch):
        monkeypatch.setattr(main, "STATIC_DIRS", ())
        with make_client() as client:
            assert client.get("/").status_code == 404
            assert client.get("/api/health").status_code == 200

    def test_chat_is_wired(self, client):
        assert client.get("/api/chat").json() == []

    def test_restart_keeps_data_and_tracks_held_tickers(self, make_client):
        with make_client() as client:
            trade(client, quantity=2)
            client.delete("/api/watchlist/AAPL")
        with make_client() as client:
            assert client.get("/api/portfolio").json()["positions"][0]["quantity"] == 2.0
            assert len(client.get("/api/watchlist").json()) == 9
            # Selling needs a price, so the unwatched ticker is being tracked
            assert trade(client, side="sell", quantity=2).status_code == 200
