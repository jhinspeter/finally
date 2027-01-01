# Market Simulator

How FinAlly simulates stock prices when `MASSIVE_API_KEY` is not set. It is one of the two sources behind the [market data interface](MARKET_INTERFACE.md).

**Status**: built in `backend/app/market/simulator.py` and `seed_prices.py`, including the `on_tick` callback. The figures below were measured from that code.

## Approach

Every 500 ms, each price takes one step of geometric Brownian motion (GBM), the standard random-walk model for stock prices:

```
S(t+dt) = S(t) × exp((mu − sigma²/2) × dt + sigma × sqrt(dt) × Z)
```

| Symbol | Meaning |
|---|---|
| `mu` | Annual drift, e.g. 0.05 for 5% |
| `sigma` | Annual volatility, e.g. 0.22 for 22% |
| `dt` | Step size as a fraction of a trading year: `0.5 / (252 × 6.5 × 3600)` ≈ 8.48e-8 |
| `Z` | Random draw from a standard normal distribution, correlated across tickers |

Prices can never go negative, and moves scale with the price. Two features are added on top: tickers move together, and there are occasional sudden jumps.

### Correlated moves

A correlation matrix is built from ticker pairs, and its Cholesky factor `L` turns independent draws into correlated ones: `Z = L @ independent_draws`.

| Pair | Correlation |
|---|---|
| Two tech stocks (AAPL, GOOGL, MSFT, AMZN, META, NVDA, NFLX) | 0.6 |
| JPM and V | 0.5 |
| TSLA with anything | 0.3 |
| Any other pair, including unknown tickers | 0.3 |

The matrix is rebuilt only when a ticker is added or removed.

### Random events

On each step, each ticker has a 0.05% chance (`DEFAULT_EVENT_PROBABILITY = 0.0005`) of jumping 2–5% up or down. With 10 tickers, that is about one event every 100 seconds.

The jump multiplies the price by `exp(±s)`, so it is symmetric in log space: an up move and a down move of the same size cancel out. Multiplying by `(1 ± s)` instead would pull prices down over time, by about 0.5% per hour per ticker at a 0.1% event rate.

## Parameters

| Ticker | Seed price | `sigma` | `mu` |
|---|---|---|---|
| AAPL | 190 | 0.22 | 0.05 |
| GOOGL | 175 | 0.25 | 0.05 |
| MSFT | 420 | 0.20 | 0.05 |
| AMZN | 185 | 0.28 | 0.05 |
| TSLA | 250 | 0.50 | 0.03 |
| NVDA | 800 | 0.40 | 0.08 |
| META | 500 | 0.30 | 0.05 |
| JPM | 195 | 0.18 | 0.04 |
| V | 280 | 0.17 | 0.04 |
| NFLX | 600 | 0.35 | 0.05 |
| Any other | 50–300, derived from the symbol | 0.25 | 0.05 |

Seed prices are plausible starting points, not current market prices.

## Code structure

| Part | Job |
|---|---|
| `seed_prices.py` | Constants only: seed prices, parameters, correlations |
| `GBMSimulator` | The math. No asyncio, no cache, so it is easy to test. |
| `SimulatorDataSource` | Implements `MarketDataSource`: runs the loop and writes to the cache |

### GBMSimulator

```python
class GBMSimulator:
    def __init__(self, tickers, dt=DEFAULT_DT, event_probability=DEFAULT_EVENT_PROBABILITY): ...
    def step(self) -> dict[str, float]: ...        # Advance every ticker once
    def add_ticker(self, ticker: str) -> None: ...
    def remove_ticker(self, ticker: str) -> None: ...
    def get_price(self, ticker: str) -> float | None: ...
    def get_tickers(self) -> list[str]: ...
```

The core of `step()`:

```python
z = self._cholesky @ np.random.standard_normal(n)

for i, ticker in enumerate(self._tickers):
    mu, sigma = self._params[ticker]["mu"], self._params[ticker]["sigma"]
    drift = (mu - 0.5 * sigma**2) * self._dt
    diffusion = sigma * math.sqrt(self._dt) * z[i]
    self._prices[ticker] *= math.exp(drift + diffusion)

    if random.random() < self._event_prob:
        self._prices[ticker] *= math.exp(random.uniform(0.02, 0.05) * random.choice([-1, 1]))

    result[ticker] = round(self._prices[ticker], 2)
```

The simulator keeps **unrounded** prices and rounds only its output. Rounding the stored price would lose most moves, since a typical step is only a cent or two. With a single ticker there is no matrix, and the independent draw is used directly.

### SimulatorDataSource

```python
async def _run_loop(self) -> None:
    while True:
        try:
            for ticker, price in self._sim.step().items():
                self._cache.update(ticker=ticker, price=price)
        except Exception:
            logger.exception("Simulator step failed")
        self._notify_tick()        # Every cycle, even after a failed step
        await asyncio.sleep(self._interval)
```

- `start()` normalizes the tickers (skipping invalid ones) and writes seed prices to the cache before the loop begins, so the first page load has data and `open_price` is exactly the seed price.
- `add_ticker()` writes a price immediately, so a new ticker can be traded at once. It raises `TickerError` only for a malformed symbol: any valid symbol is accepted.
- Everything runs on the event loop. One step for 10 tickers takes about 0.04 ms, so no thread is needed.

## What to expect

| Measure | Result |
|---|---|
| Typical move per step (standard deviation) | $0.01 (JPM) to $0.09 (NVDA) |
| Steps with no visible change after rounding | 4% (NVDA) to 36% (JPM) |
| AAPL–MSFT correlation | 0.59 (target 0.6) |
| Median 1-hour move (AAPL, 200 runs) without events | 0.35% |
| Median 1-hour move with events at the default 0.05% | **4.9%** |
| Median 1-hour move with events at 0.1% (the old default) | 6.7% |

**Events, not GBM, drive most of the movement.** This keeps a short demo lively, but over hours prices drift away from their seeds. The simulator also runs around the clock, with no market close. For calmer long sessions, lower `event_probability`: at 0.0001 there is an event about every 8 minutes.

Prices are not saved. A restart returns every ticker to its seed price while positions keep their average cost, so P&L jumps. Unknown tickers also return to the same price, because it is derived from the symbol.

## Testing

- Use `event_probability=0` to test GBM alone, and `1.0` to force an event on every step.
- For repeatable runs, seed both generators: `np.random.seed(1)` and `random.seed(1)`.
- Pass a short `update_interval` to `SimulatorDataSource` to keep async tests fast.

Tests are in `backend/tests/market/test_simulator.py`, `test_simulator_source.py` and `test_session_open.py`. They cover the full 10-ticker matrix, the measured AAPL–MSFT correlation, the unbiased events, and `on_tick`. Async tests wait for a number of `on_tick` calls rather than sleeping for a fixed time.
