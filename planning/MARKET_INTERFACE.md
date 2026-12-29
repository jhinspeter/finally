# Market Data Interface

The one Python API that FinAlly uses for stock prices. It uses Massive if `MASSIVE_API_KEY` is set and the simulator otherwise. See [MASSIVE_API.md](MASSIVE_API.md) and [MARKET_SIMULATOR.md](MARKET_SIMULATOR.md) for the two sources.

## Status

`backend/app/market/` already implements the basic structure. This document is the target design, and **these parts are not in the code yet**:

| Change | Why |
|---|---|
| Replace `massive_client.py` | The current version never stores a price: it builds the wrong URL and reads a field that doesn't exist. Its tests miss this because they mock the client. |
| End-of-day fallback | Free keys cannot use snapshots |
| `UnknownTickerError` | PLAN.md section 6 requires unknown tickers to be rejected |
| `open_price`, `session_change_percent` | PLAN.md section 6 |
| `on_tick` callback | PLAN.md section 7 (portfolio snapshots) |

The full design was prototyped outside the repo and run against a fake Massive server, not the live API.

## Design

```
create_market_data_source()      reads MASSIVE_API_KEY
        │
        ├── MassiveDataSource    snapshots, or end-of-day closes on a free key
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
from app.market import PriceCache, create_market_data_source

cache = PriceCache()
source = create_market_data_source(cache, on_tick=record_snapshot_if_due)
await source.start(["AAPL", "MSFT"])   # Watchlist plus held tickers

cache.get_price("AAPL")                # 191.75, or None if there is no price yet
cache.get("AAPL")                      # PriceUpdate, or None
cache.get_all()                        # dict[str, PriceUpdate]

await source.add_ticker("PYPL")        # Raises UnknownTickerError
await source.remove_ticker("PYPL")     # Also removes it from the cache
await source.stop()
```

Start and stop the source in FastAPI's `lifespan`. Callers must trim, uppercase and check tickers against `^[A-Z]{1,5}$` first; sources expect clean input.

## Source interface

```python
class UnknownTickerError(ValueError):
    """The provider has no data for this ticker."""


class MarketDataSource(ABC):
    @abstractmethod
    async def start(self, tickers: list[str]) -> None: ...

    @abstractmethod
    async def stop(self) -> None: ...

    @abstractmethod
    async def add_ticker(self, ticker: str) -> None: ...

    @abstractmethod
    async def remove_ticker(self, ticker: str) -> None: ...

    @abstractmethod
    def get_tickers(self) -> list[str]: ...
```

| Method | Contract |
|---|---|
| `start` | Call once. Tries to fill the cache before returning, then starts the background task. Does not raise if the API is down. |
| `stop` | Safe to call more than once |
| `add_ticker` | No-op if already tracked. Normally has a price on return. Raises `UnknownTickerError` if the provider has no data, which the API returns as a 400. |
| `remove_ticker` | No-op if not tracked. The caller must first check that no position is held. |

`on_tick` is an optional `Callable[[], None]` constructor argument for both sources. It runs on the event loop after each update cycle, so it must be quick. An exception in it is logged and does not stop prices.

## PriceUpdate

An immutable dataclass, and the only data type that leaves this module.

| Field | Meaning |
|---|---|
| `ticker` | Symbol |
| `price` | Latest price, 2 decimals |
| `previous_price` | Price at the previous update |
| `open_price` | First price recorded since the ticker was tracked |
| `timestamp` | Unix seconds |
| `change`, `change_percent`, `direction` | Computed against `previous_price` |
| `session_change_percent` | Computed against `open_price` |

`to_dict()` returns all of these, and is the SSE payload.

## PriceCache

Holds one `PriceUpdate` per ticker, behind a lock. It carries `open_price` forward on each update:

```python
prev = self._prices.get(ticker)
previous_price = prev.price if prev else price
open_price = prev.open_price if prev else price
```

Removing a ticker deletes its entry, so its open price resets if it is added again. `cache.version` goes up on every write, and the SSE stream sends an event when it changes. A Massive poll with unchanged prices therefore still sends an event, with `direction: "flat"`, which is harmless.

## Choosing the source

```python
def create_market_data_source(
    price_cache: PriceCache,
    on_tick: Callable[[], None] | None = None,
) -> MarketDataSource:
    api_key = os.environ.get("MASSIVE_API_KEY", "").strip()
    if api_key:
        return MassiveDataSource(api_key=api_key, price_cache=price_cache, on_tick=on_tick)
    return SimulatorDataSource(price_cache=price_cache, on_tick=on_tick)
```

A bad key never falls back to the simulator, because simulated prices would then look real. Errors are logged and prices stay missing.

## Massive source

| Plan | Behavior |
|---|---|
| Advanced | Last trade price, every 5 seconds |
| Developer | Same, 15 minutes delayed |
| Starter | Latest minute bar close, 15 minutes delayed |
| Basic (free) | Snapshot returns 403, so it switches to the latest daily closes, refreshed hourly. **Prices do not move during the day.** |

- **Interval**: 5 seconds. PLAN.md suggests 15 seconds to stay within the free limit, but free keys can't poll snapshots and paid plans have no request limit.
- **Free limit**: finding the latest close takes at most 4 requests after the first 403. That uses all 5 requests allowed per minute, but later polls and ticker changes use the stored data and make no requests.
- **Validation**: a new ticker is valid if it has a price. If it doesn't, the previous-day endpoint decides, because snapshots can be empty after the nightly reset. If that check fails with an API error, the ticker is accepted, and a trade on it returns "No price available" until a price arrives.

Complete `massive_client.py`:

```python
"""Massive (formerly Polygon.io) REST source for real market data."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from massive import RESTClient
from massive.exceptions import BadResponse

from .cache import PriceCache
from .interface import MarketDataSource, UnknownTickerError

logger = logging.getLogger(__name__)

EOD_REFRESH_SECONDS = 3600
EOD_LOOKBACK_WEEKDAYS = 4  # Stays within the free plan's 5 requests/minute


def extract_price(snap) -> tuple[float, float] | None:
    """Return (price, unix_seconds) from a TickerSnapshot, or None if it has no price."""
    if snap.last_trade and snap.last_trade.price:
        return snap.last_trade.price, snap.last_trade.sip_timestamp / 1e9  # ns
    if snap.min and snap.min.close:
        return snap.min.close, snap.min.timestamp / 1e3  # ms
    for bar in (snap.day, snap.prev_day):
        if bar and bar.close:
            return bar.close, time.time()
    return None


class MassiveDataSource(MarketDataSource):
    """Polls snapshots, or end-of-day closes if the plan has no snapshots."""

    def __init__(
        self,
        api_key: str,
        price_cache: PriceCache,
        poll_interval: float = 5.0,
        on_tick: Callable[[], None] | None = None,
    ) -> None:
        # retries=0: the client would otherwise retry a 429 three times, using up
        # the quota. The poll loop is the retry.
        self._client = RESTClient(api_key=api_key, retries=0)
        self._cache = price_cache
        self._interval = poll_interval
        self._on_tick = on_tick
        self._tickers: list[str] = []
        self._task: asyncio.Task | None = None
        self._eod_mode = False
        self._eod: dict[str, tuple[float, float]] = {}  # Whole market: ticker -> (close, ts)
        self._eod_fetched_at = 0.0

    async def start(self, tickers: list[str]) -> None:
        self._tickers = list(tickers)
        await self._poll_once()
        self._task = asyncio.create_task(self._poll_loop(), name="massive-poller")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def add_ticker(self, ticker: str) -> None:
        """Validate and track a ticker. Raises UnknownTickerError if it has no data."""
        if ticker in self._tickers:
            return
        self._tickers.append(ticker)
        await self._poll_once()
        if ticker not in self._cache and not await self._exists(ticker):
            await self.remove_ticker(ticker)
            raise UnknownTickerError(f"Unknown ticker: {ticker}")

    async def remove_ticker(self, ticker: str) -> None:
        self._tickers = [t for t in self._tickers if t != ticker]
        self._cache.remove(ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)

    # --- Internal ---

    async def _poll_loop(self) -> None:
        while True:
            await asyncio.sleep(self._interval)
            await self._poll_once()

    async def _poll_once(self) -> None:
        if self._tickers:
            try:
                self._write(await self._fetch())
            except Exception:
                logger.exception("Massive poll failed; retrying in %.0fs", self._interval)
        if self._on_tick:
            try:
                self._on_tick()
            except Exception:
                logger.exception("on_tick callback failed")

    def _write(self, prices: dict[str, tuple[float, float]]) -> None:
        # Iterate the current list: a ticker removed mid-request must not reappear.
        for ticker in self._tickers:
            if ticker in prices:
                price, timestamp = prices[ticker]
                self._cache.update(ticker, price, timestamp)

    async def _fetch(self) -> dict[str, tuple[float, float]]:
        if not self._eod_mode:
            try:
                return await asyncio.to_thread(self._fetch_snapshots, list(self._tickers))
            except BadResponse as e:
                if "NOT_AUTHORIZED" not in str(e):
                    raise
                logger.warning("Plan has no snapshot access; using end-of-day prices")
                self._eod_mode = True
        if time.time() - self._eod_fetched_at > EOD_REFRESH_SECONDS:
            self._eod_fetched_at = time.time()  # Set first, so failures don't hammer the API
            self._eod = await asyncio.to_thread(self._fetch_eod) or self._eod
        return self._eod

    def _fetch_snapshots(self, tickers: list[str]) -> dict[str, tuple[float, float]]:
        # Pass the string "stocks", not SnapshotMarketType.STOCKS (see MASSIVE_API.md).
        snapshots = self._client.get_snapshot_all("stocks", tickers)
        priced = {snap.ticker: extract_price(snap) for snap in snapshots}
        return {ticker: price for ticker, price in priced.items() if price}

    def _fetch_eod(self) -> dict[str, tuple[float, float]]:
        """Closing prices for the whole market on the latest available trading day."""
        day = datetime.now(UTC).date()
        attempts = 0
        while attempts < EOD_LOOKBACK_WEEKDAYS:
            day -= timedelta(days=1)
            if day.weekday() >= 5:
                continue
            attempts += 1
            try:
                bars = self._client.get_grouped_daily_aggs(day.isoformat())
            except BadResponse as e:
                if "NOT_AUTHORIZED" not in str(e):
                    raise
                continue  # Not published to this plan yet
            if bars:  # Empty on market holidays
                return {bar.ticker: (bar.close, bar.timestamp / 1e3) for bar in bars}
        return {}

    async def _exists(self, ticker: str) -> bool:
        """Check a ticker that has no price yet. API errors count as existing."""
        if self._eod_mode:
            return not self._eod  # Known only once end-of-day data has loaded
        try:
            return bool(await asyncio.to_thread(self._client.get_previous_close_agg, ticker))
        except Exception:
            logger.exception("Could not validate %s; accepting it", ticker)
            return True
```

## Files

```
backend/app/market/
├── models.py          PriceUpdate
├── cache.py           PriceCache
├── interface.py       MarketDataSource, UnknownTickerError
├── factory.py         create_market_data_source
├── massive_client.py  MassiveDataSource
├── simulator.py       GBMSimulator, SimulatorDataSource
├── seed_prices.py     Simulator constants
└── stream.py          SSE endpoint
```

## Tests to add

Test the Massive source with a real `RESTClient` pointed at a local HTTP server (`RESTClient(..., base=url)`). Mocking the client is what hid the current bugs.

- Request path is `/v2/snapshot/locale/us/markets/stocks/tickers`
- Price and timestamp are right with and without `lastTrade`
- A 403 switches to end-of-day closes, stepping back over holidays and unpublished days
- A 429 uses one request and the poller keeps running
- An unknown ticker raises, and a valid ticker with no current price is accepted
- A ticker removed during a poll does not return to the cache
- `open_price` stays fixed across updates and resets after removal
- `on_tick` runs each cycle for both sources
