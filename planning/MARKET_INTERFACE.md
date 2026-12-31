# Market Data Interface

FinAlly uses this one Python API for stock prices. It uses Massive if `MASSIVE_API_KEY` is set and the simulator otherwise. See [MASSIVE_API.md](MASSIVE_API.md) and [MARKET_SIMULATOR.md](MARKET_SIMULATOR.md) for the two sources, and [MARKET_DATA_DESIGN.md](MARKET_DATA_DESIGN.md) for the full design.

**Status:** implemented in `backend/app/market/`. This document describes the code as it is; if the two ever disagree, the code wins.

## Design

```
create_market_data_source()      reads MASSIVE_API_KEY
        │
        ├── MassiveDataSource    snapshot poller (paid Massive plan)
        └── SimulatorDataSource  GBM simulator
                │ writes
                ▼
            PriceCache           latest price per ticker
                │ reads
                ▼
        SSE stream, trades, portfolio valuation
```

Sources **push** into the cache on their own schedule, and everything else reads only the cache. Consumers never know which source is running, and a slow API call never delays a request that reads prices.

## Using it

```python
from app.market import PriceCache, TickerError, create_market_data_source

cache = PriceCache()
source = create_market_data_source(cache, on_tick=record_snapshot_if_due)
await source.start(["AAPL", "MSFT"])   # Watchlist plus held tickers

cache.get_price("AAPL")                # 191.75, or None if there is no price yet
cache.get("AAPL")                      # PriceUpdate, or None
cache.get_all()                        # dict[str, PriceUpdate]

await source.add_ticker("pypl")        # Normalized to PYPL; may raise TickerError
await source.remove_ticker("PYPL")     # Also removes it from the cache
await source.stop()
```

Start and stop the source in FastAPI's `lifespan`, and run uvicorn with `--timeout-graceful-shutdown 2` so that open SSE streams cannot block shutdown.

## Source interface

```python
class MarketDataSource(ABC):
    async def start(self, tickers: list[str]) -> None: ...
    async def stop(self) -> None: ...
    async def add_ticker(self, ticker: str) -> None: ...
    async def remove_ticker(self, ticker: str) -> None: ...
    def get_tickers(self) -> list[str]: ...
```

| Method | Contract |
|---|---|
| `start` | Call once. Skips invalid symbols with a warning, fills the cache where possible, then starts the background task. Does not raise if the API is down. |
| `stop` | Safe to call more than once |
| `add_ticker` | No-op if already tracked. Raises `TickerError` for a malformed symbol, for an unknown one (Massive), or if Massive can't be reached. The message is safe to return as a 400. Normally the price is available on return. |
| `remove_ticker` | No-op if not tracked or invalid. The caller must first check that no position is held. |

All methods normalize tickers (trim, uppercase, `^[A-Z]{1,5}$`), so routes may pass raw input. `normalize_ticker()` is exported for routes that need a clean symbol before calling the source.

`on_tick` is an optional `Callable[[], None]` passed to the factory or to either source's constructor. It runs on the event loop at the end of **every** update cycle, including failed polls and cycles with nothing tracked, so portfolio snapshots have no gaps. It must be quick. An exception in it is logged as `on_tick callback failed` and does not stop prices.

| | Simulator | Massive |
|---|---|---|
| `start()` | Seeds the cache with seed prices, starts the loop | One poll, then starts the loop |
| `add_ticker()` | Accepts any valid symbol, price available at once | Snapshot lookup, then the previous-day bar if the snapshot is empty; unknown symbols are rejected |
| Update cycle | Every 0.5 s | Every 15 s (`poll_interval`) |

## PriceUpdate

An immutable dataclass, and the only data type that leaves this module.

| Field | Meaning |
|---|---|
| `ticker` | Symbol |
| `price` | Latest price, 2 decimals |
| `previous_price` | Price at the previous update |
| `open_price` | Session open: first price recorded since the ticker was tracked. Required. |
| `timestamp` | Unix seconds when the price was recorded (poll time in Massive mode) |
| `change`, `change_percent`, `direction` | Computed against `previous_price` |
| `session_change_percent` | Computed against `open_price` |

`to_dict()` returns all of these, and is the SSE payload for one ticker.

## PriceCache

The cache holds one `PriceUpdate` per ticker, behind a lock. It rounds each price to 2 decimals and carries `open_price` forward from the first update. `remove()` deletes the entry, so the open price resets if the ticker is added again.

`version` goes up when a price changes or a ticker is added or removed. Writing the same price again stores the update, now with `direction: "flat"`, but does not change `version`. The SSE stream checks `version` every 500 ms and sends all tickers when it has changed. In Massive mode, a poll that returns unchanged prices therefore sends no event.

## Choosing the source

```python
def create_market_data_source(price_cache, on_tick=None) -> MarketDataSource:
    api_key = os.environ.get("MASSIVE_API_KEY", "").strip()
    if api_key:
        return MassiveDataSource(api_key=api_key, price_cache=price_cache, on_tick=on_tick)
    return SimulatorDataSource(price_cache=price_cache, on_tick=on_tick)
```

A bad key never falls back to the simulator, because simulated prices would then look real. Errors are logged and prices stay missing.

## Massive source

- **Endpoint**: `get_snapshot_all("stocks", tickers)`, one request for all tracked tickers. Price fallback order: last trade, minute bar close, day close, previous day close.
- **Plan**: snapshots need a paid stocks plan. On the free plan every poll gets 403. The source logs one clear error explaining this, and `add_ticker` raises "market data is unavailable". An end-of-day fallback for free keys was designed (in an earlier version of this file: `git show f85f79d:planning/MARKET_INTERFACE.md`) but not built.
- **Retries**: `RESTClient(retries=0)`, so a 429 costs one request. The poll loop is the retry.
- **Races**: changes to the watchlist are serialized, so a remove that arrives during an add's lookup wins. A ticker removed while a poll is in flight is not written back to the cache.

## Tests

The Massive tests run the real `RESTClient` against a local fake HTTP server (`RESTClient(..., base=url)`), which returns 404 for any path the code should not call. Mocking the client is what hid the original wrong-URL bug. See `backend/tests/market/test_massive.py`.
