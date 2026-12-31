# Backend — Developer Guide

## Project Setup

```bash
cd backend
uv sync --extra dev   # Install all dependencies including test/lint tools
```

## Running the Server

`app/main.py` (the FastAPI app and its lifespan) is not written yet. When it is, always pass
`--timeout-graceful-shutdown`: an open SSE stream otherwise keeps uvicorn waiting forever on
shutdown, and the lifespan cleanup never runs.

```bash
uv run uvicorn app.main:app --port 8000 --timeout-graceful-shutdown 2
```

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

Default tickers: AAPL, GOOGL, MSFT, AMZN, TSLA, NVDA, META, JPM, V, NFLX. Seed prices and per-ticker volatility/drift params are in `app/market/seed_prices.py`. Simulated prices are not saved: a restart returns every ticker to its seed price.

## Running Tests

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
