# FinAlly Backend

FastAPI backend for the FinAlly AI Trading Workstation.

## Structure

- `app/` - Application code
  - `main.py` - FastAPI app: lifespan, routers, static frontend
  - `services/` - Trading, portfolio and watchlist rules (`TradingService`)
  - `routes/` - Portfolio, watchlist and health endpoints
  - `db/` - SQLite schema, seed data and queries
  - `chat/` - AI chat (LiteLLM via OpenRouter) and its endpoints
  - `market/` - Market data subsystem
    - `models.py` - PriceUpdate dataclass
    - `cache.py` - Thread-safe price cache
    - `interface.py` - MarketDataSource abstract interface
    - `simulator.py` - GBM-based market simulator
    - `massive_client.py` - Massive/Polygon.io API client
    - `factory.py` - Data source factory
    - `stream.py` - SSE streaming endpoint
    - `seed_prices.py` - Default ticker prices and parameters
    - `tickers.py` - Ticker validation (`normalize_ticker`, `TickerError`)

- `tests/` - Unit and integration tests
  - One folder per package above

## Running the Server

```bash
uv run uvicorn app.main:app --port 8000 --timeout-graceful-shutdown 2
```

`--timeout-graceful-shutdown` stops open SSE streams from blocking shutdown.

The API is described in `planning/PLAN.md` Section 9. FastAPI's interactive docs are at `/docs`.

## Running Tests

```bash
# Install dependencies
uv sync --extra dev

# Run all tests
uv run --extra dev pytest

# Run with coverage
uv run --extra dev pytest --cov=app --cov-report=html

# Run specific test file
uv run --extra dev pytest tests/market/test_simulator.py

# Run with verbose output
uv run --extra dev pytest -v
```

## Environment Variables

Read from the `.env` file in the project root.

- `OPENROUTER_API_KEY` - Needed for AI chat. Without it the app runs, and the chat replies that it is not configured.
- `LLM_MOCK` - Optional. `true` gives fixed chat replies without calling an LLM.
- `FINALLY_DB_PATH` - Optional. SQLite file, by default `db/finally.db` in the project root.
- `MASSIVE_API_KEY` - Optional. If set, use real market data from Massive API. Needs a paid Massive stocks plan: the free plan has no snapshot access and gives no prices. If not set, use the built-in simulator.

## Development

```bash
# Install dependencies
uv sync --extra dev

# Run linter
uv run --extra dev ruff check .

# Format code
uv run --extra dev ruff format .
```
