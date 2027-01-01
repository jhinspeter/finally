# Backend — Developer Guide

## Project Setup

```bash
cd backend
uv sync --extra dev   # Install all dependencies including test/lint tools
```

## Running the Server

Always pass `--timeout-graceful-shutdown`: an open SSE stream otherwise keeps uvicorn waiting
forever on shutdown, and the lifespan cleanup never runs.

```bash
uv run uvicorn app.main:app --port 8000 --timeout-graceful-shutdown 2
```

`app/main.py` loads the root `.env` at import. The database is `<project root>/db/finally.db`, or
`FINALLY_DB_PATH`. The frontend is served from `backend/static/` if it exists, else `frontend/out/`;
without either, only the API runs.

## How the App Fits Together

- **`app/main.py`**: `create_app()` returns a new app; its lifespan opens the database, starts the
  market data source with watchlist ∪ positions, and adds the routers that need them. Run each app
  only once (tests call `create_app()` per client). The `/api/*` JSON 404 and the static files match
  everything, so new routers go before `_add_fallback_routes()`.
- **`app/services/`**: `TradingService` holds all trading, valuation and watchlist rules. The routes
  and the chat both use it; don't change cash, positions or the watchlist anywhere else.
- **`app/routes/`**: thin routers over the service. `errors.py` maps `TradingError` and `TickerError`
  to 400 and `NotFoundError` to 404, so routes need no try/except.
- **`app/db/`**: SQLite functions. Writes don't commit by themselves; wrap them in `transaction(conn)`.
- **`app/chat/`**: the AI chat: prompt, LLM call, mock mode and action execution.

### Concurrency

There is one SQLite connection, used only on the event loop: routes are `async def` and database
calls are synchronous. Never `await` inside `transaction(conn)`, because other requests share the
connection. `TradingService` also runs its changes one at a time with a lock, because they await
the market data source between database steps.

### Behavior worth knowing

- A position without a cached price (Massive only) is valued at its average cost, and no snapshot is
  recorded until every position has a price.
- A trade in an untracked ticker adds it to the watchlist first, and it stays there if the trade fails.
- A sell that would leave less than 0.1 shares sells everything; the trade reports the quantity
  really sold.

## Market Data API

The market data subsystem lives in `app/market/`. Use these imports:

```python
from app.market import (
    PriceCache, PriceUpdate, MarketDataSource, TickerError,
    create_market_data_source, create_stream_router, normalize_ticker,
)
```

### Core Types

- **`PriceUpdate`** — Immutable dataclass: `ticker`, `price`, `previous_price`, `open_price` (session open, required), `timestamp`, plus properties `change`, `change_percent`, `session_change_percent`, `direction` ("up"/"down"/"flat"), and `to_dict()` (the SSE payload for one ticker).

- **`PriceCache`** — Thread-safe in-memory store. Key methods:
  - `update(ticker, price, timestamp=None) -> PriceUpdate` — rounds to 2 decimals; the first update sets `open_price`
  - `get(ticker) -> PriceUpdate | None`
  - `get_price(ticker) -> float | None` — `None` means "No price available" for a trade
  - `get_all() -> dict[str, PriceUpdate]`
  - `remove(ticker)` — also forgets the open price, so a re-added ticker starts a new session
  - `version` — goes up when a price changes or a ticker is added or removed (not when the same price is written again). The SSE stream sends an event when it changes.

- **`MarketDataSource`** — Abstract interface implemented by `SimulatorDataSource` and `MassiveDataSource`. Lifecycle: `start(tickers)` -> `add_ticker()` / `remove_ticker()` -> `stop()`. Every method normalizes tickers itself, so raw input is fine:
  - `start()` skips invalid symbols with a warning.
  - `add_ticker()` raises `TickerError` for an invalid symbol; in Massive mode also for an unknown one, or if the API can't be reached.
  - `remove_ticker()` is a no-op for invalid or untracked symbols. Call it only when no position is held.

- **`normalize_ticker(raw)`** — Trims, uppercases and checks `^[A-Z]{1,5}$`. Raises `TickerError`, whose message is safe to show to the user (return it as a 400, or put it in a chat action's `error`).

- **`create_market_data_source(cache, on_tick=None)`** — Factory. Returns `MassiveDataSource` if `MASSIVE_API_KEY` is set, otherwise `SimulatorDataSource`. `on_tick` is called on the event loop after every update cycle (0.5s simulator, 15s Massive), including failed polls and when nothing is tracked. Keep it fast; exceptions are logged and ignored. Use it for the 30s portfolio snapshot.

Massive mode needs a **paid** plan: free keys get 403 on snapshots, which is logged once as an error, and no prices arrive.

### SSE Streaming

```python
from app.market import create_stream_router

app.include_router(create_stream_router(price_cache))  # A new router per call
# Endpoint: GET /api/stream/prices (text/event-stream)
```

The stream starts with `retry: 1000`, sends all tracked tickers whenever anything changed (an empty `{}` once the last one is removed), and sends a `: ping` comment after 15s of silence.

### Seed Data

Default tickers: AAPL, GOOGL, MSFT, AMZN, TSLA, NVDA, META, JPM, V, NFLX. Seed prices and per-ticker volatility/drift params are in `app/market/seed_prices.py`. Simulated prices are not saved: a restart returns every ticker to its seed price. Tickers not in that file get one between $50 and $300 derived from the symbol, so it is the same on every start.

## Running Tests

`tests/conftest.py` blanks the API keys, so tests never use the real ones from `.env`.

```bash
uv run --extra dev pytest -v              # All tests
uv run --extra dev pytest --cov=app       # With coverage
uv run --extra dev ruff check app/ tests/ # Lint
uv run --extra dev ruff format app/ tests/
```

## Demo

```bash
uv run --extra dev market_data_demo.py   # Live terminal dashboard with simulated prices
```
