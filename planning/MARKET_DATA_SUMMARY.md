# Market Data Backend — Summary

**Status:** Complete and tested. The 2026-12-31 review ([MARKET_DATA_REVIEW.md](MARKET_DATA_REVIEW.md)) found 1 high, 6 medium and 8 low issues, and all of them are fixed. The code in `backend/app/market/` is the source of truth. `backend/CLAUDE.md` is the quick API reference for downstream agents.

## What Was Built

A market data subsystem in `backend/app/market/` (9 modules) that provides simulated or real prices through one interface.

```
create_market_data_source(cache, on_tick)   reads MASSIVE_API_KEY
        │
        ├── SimulatorDataSource  →  GBM simulator (default, no API key needed)
        └── MassiveDataSource    →  Massive (Polygon.io) REST poller, paid plan only
                │ writes
                ▼
           PriceCache (thread-safe, in-memory, session open price per ticker)
                │ reads
                ├──→ SSE stream  GET /api/stream/prices
                ├──→ Portfolio valuation
                └──→ Trade execution
```

| File | Purpose |
|------|---------|
| `models.py` | `PriceUpdate`: a frozen dataclass with `ticker`, `price`, `previous_price`, `open_price`, `timestamp`; computes `change`, `change_percent`, `session_change_percent` and `direction`; `to_dict()` is the SSE payload |
| `cache.py` | `PriceCache`: a thread-safe store whose version counter goes up only on a real change, which drives SSE change detection |
| `tickers.py` | `normalize_ticker()` and `TickerError`, whose message is safe to show the user |
| `interface.py` | `MarketDataSource` ABC, the shared `_notify_tick()`, and normalization helpers |
| `seed_prices.py` | Seed prices, per-ticker drift and volatility, correlation groups |
| `simulator.py` | `GBMSimulator` (Cholesky-correlated GBM with log-symmetric random events) and `SimulatorDataSource` |
| `massive_client.py` | `MassiveDataSource`: polls snapshots with the `massive` client, validates new tickers |
| `factory.py` | `create_market_data_source()` |
| `stream.py` | `create_stream_router()`: the SSE endpoint with a heartbeat |

## Behavior Downstream Code Relies On

- **Session open price.** A ticker's first cached price is its `open_price`. It resets if the ticker is removed and added again. `session_change_percent` is shown as "Chg %".
- **`on_tick`.** Called on the event loop after every cycle (0.5 s simulator, 15 s Massive), including failed polls and cycles with nothing tracked. Errors in it are logged as `on_tick callback failed` and do not stop prices.
- **Tickers.** All source methods normalize input. `add_ticker()` raises `TickerError` for invalid symbols; in Massive mode also for unknown symbols, checked against the snapshot and then the previous-day bar, or when the API can't be reached. `remove_ticker()` is a no-op for invalid or untracked symbols.
- **SSE.** The stream starts with `retry: 1000` and sends all tracked tickers whenever any price changed or a ticker came or went. It sends `: ping` after 15 s of silence. Each `create_stream_router()` call returns a new router.
- **Shutdown.** Run uvicorn with `--timeout-graceful-shutdown 2`. Without it, an open SSE stream blocks shutdown and the lifespan cleanup never runs. This was verified.
- **Massive needs a paid plan.** A free key gets 403 on snapshots, which is logged once with an explanation. No prices arrive, and tickers can't be added.
- **Simulator restarts.** Prices are not saved, so a restart resets every price to its seed while average costs persist.

## Tests

**129 tests, all passing**, stable over 10 runs. Lint and format are clean. Coverage is **99%**.

| Module | Covers |
|---|---|
| `test_models.py` | Price math, required `open_price`, `to_dict` fields |
| `test_cache.py` | Updates, rounding, version semantics, open price, concurrent writers |
| `test_session_open.py` | `open_price`/`session_change_percent`, `on_tick` (empty, failed step, failing callback) |
| `test_tickers.py` | Normalization and rejection |
| `test_simulator.py` | GBM, the 10-ticker correlation matrix, measured correlation, unbiased events |
| `test_simulator_source.py` | Lifecycle, seeding, normalization, interval |
| `test_massive.py` | The real `RESTClient` against a local fake Massive server: URL, price fallbacks, error codes with no retries, free-plan 403, ticker validation, races, `on_tick` |
| `test_stream.py` | Retry line, change-only events, empty state, heartbeat, disconnect, cancellation, router factory |
| `test_factory.py` | Source selection from `MASSIVE_API_KEY` |

Massive mode has been tested against a fake server only, never with a real key.

## Usage

```python
from app.market import PriceCache, TickerError, create_market_data_source, create_stream_router

cache = PriceCache()
source = create_market_data_source(cache, on_tick=record_snapshot_if_due)
await source.start(watchlist + held_tickers)       # In the FastAPI lifespan
app.include_router(create_stream_router(cache))

cache.get_price("AAPL")                            # float, or None: "No price available"
try:
    await source.add_ticker(user_input)
except TickerError as e:
    raise HTTPException(400, str(e))
await source.remove_ticker("PYPL")                 # Only if no position is held
await source.stop()
```

## Demo

```bash
cd backend
uv run --extra dev market_data_demo.py
```

This runs a Rich terminal dashboard showing all 10 tickers with sparklines and an event log, for 60 seconds or until Ctrl+C.
