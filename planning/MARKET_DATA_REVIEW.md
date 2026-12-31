# Market Data Backend — Code Review

**Date:** 2026-12-31
**Commit reviewed:** `348b990` (main, after PR #7 "session open price and on_tick" and PR #8 "Fix Massive market data mode and validate tickers")
**Scope:** `backend/app/market/` (9 modules), `backend/tests/market/` (8 test modules), and the planning docs that describe them (`PLAN.md` §6–7, `MARKET_DATA_DESIGN.md`, `MARKET_INTERFACE.md`, `MARKET_SIMULATOR.md`, `MASSIVE_API.md`, `MARKET_DATA_SUMMARY.md`, `backend/CLAUDE.md`).
**Earlier review:** `archive/MARKET_DATA_REVIEW.md` (2026-02-10). Its items are fixed except where noted below.

---

## 0. Resolution (2026-12-31, branch `fix/market-data-review`)

All findings below have been addressed. Results after the fixes: **129 tests pass** (stable over 10 runs), `ruff check` and `ruff format --check` are clean, and coverage is **99%** (`stream.py` went from 33% to 97%).

| Finding | Fix |
|---|---|
| H1 Massive free plan | Decided to require a paid plan. This is documented in the README, `backend/README.md`, PLAN.md §6, `backend/CLAUDE.md` and the planning docs. The first 403 logs one error explaining the cause (`NO_SNAPSHOT_ACCESS`), and `add_ticker` then says "market data is unavailable". No end-of-day fallback was built. |
| M1 Shutdown blocked by SSE | `--timeout-graceful-shutdown 2` is documented for the dev command and in PLAN.md §12 for the Dockerfile `CMD`. Verified: without the flag, uvicorn was still running after 12 s and the lifespan shutdown never ran; with it, uvicorn exited in 2.1 s and the lifespan shutdown ran. The generator no longer swallows `CancelledError`, and a test checks this. |
| M2 Router and stream tests | The router is created inside `create_stream_router()`. The new `test_stream.py` (8 tests) covers the retry line, change-only events, the empty state, the heartbeat, disconnect, cancellation, independent routers and response headers. |
| M3 `on_tick` | `MarketDataSource._notify_tick()` runs at the end of every cycle in both sources, including failed polls, failed steps and cycles with nothing tracked. Errors are logged as `on_tick callback failed`. The Massive test was inverted, and tests were added for each case. |
| M4 Events without changes | `version` goes up only when the rounded price changes, and on `remove()`. The stream sends `{}` once the last ticker is removed. |
| M5 Massive validation | An empty snapshot is checked against the previous-day bar before the ticker is rejected. Adds and removes are serialized with an `asyncio.Lock`, so a remove during an add's lookup wins. Both are tested, and the race test fails when the lock is taken out. Rejecting a ticker during an outage was kept, and the docs now say so. |
| M6 Docs | `MARKET_DATA_SUMMARY.md`, `MARKET_INTERFACE.md` and `backend/CLAUDE.md` were rewritten to match the code. `MARKET_SIMULATOR.md` was updated. `MARKET_DATA_DESIGN.md` is marked as implemented and lists where the built code differs. `backend/README.md` had wrong commands (`uv sync --dev` does not install the `dev` extra), which are fixed. |
| L1 | `open_price` is a required field. |
| L2 | `timestamp is None` check. The Massive docstring says that prices are stamped with poll time. |
| L3 | One rule: every source method normalizes its input. `start()` skips invalid symbols and `remove_ticker()` ignores them. |
| L4 | Shocks are now `×exp(±s)`, which has no downward bias (tested deterministically), and the default probability is 0.0005. Measured median one-hour move: 4.9%, down from 6.7%. |
| L5 | `: ping` heartbeat after 15 s of silence; the `Connection` header was removed. |
| L6 | `massive>=2.2,<3`; `rich` moved to the `dev` extra. The demo runs with `uv run --extra dev`. |
| L7 | Formatted. The redundant `conftest` fixture and `asyncio` mark were removed. Timing-based tests now wait for `on_tick` counts. Added tests for the 10-ticker matrix, the measured correlation and concurrent writers. Some tests still use private attributes where there is no public equivalent (`_cholesky`, `_client`, `_on_tick`, `_sim`, `_poll_once`). |
| L8 | Logs the de-duplicated ticker count; the rounding test is simpler. |

Still open: Massive mode has never been run against the live API.

The original review follows unchanged.

---

## 1. Verdict

The **simulator path is ready** for the API layer to build on. The cache, the `PriceUpdate` model, ticker validation, the GBM simulator and the `on_tick` hook do what PLAN.md asks, and they are well tested. The Massive rewrite in PR #8 is a real improvement: its tests now run the real `RESTClient` against a local fake server, the kind of test that would have caught the earlier wrong-URL and missing-field bugs.

Fix these before or while building `main.py`:

1. **Massive mode does not work on a free key** and nothing tells the user (§3, H1). This needs a decision.
2. **An open SSE connection blocks server shutdown.** I reproduced this (§3, M1).
3. **The SSE router is still a module-level object**, and `stream.py` has no tests (§3, M2).
4. **`on_tick` does not run after a failed Massive poll** or when no tickers are tracked, which is the opposite of what the design specifies (§3, M3).
5. **The planning docs no longer match the code** (§3, M6). Agents treat these docs as the contract, so this matters more than it would in a normal project.

---

## 2. Test Results

Run from `backend/` with `uv sync --extra dev`:

| Check | Result |
|---|---|
| `pytest` | **100 passed** in about 1.7 s. I ran it 5 times with no flakes. |
| `pytest -W default` | No warnings |
| `ruff check app/ tests/` | Clean |
| `ruff format --check` | **3 files would be reformatted**: `test_models.py`, `test_simulator.py`, `test_simulator_source.py` |
| Coverage | **93% overall** |

| Module | Coverage | Missing |
|---|---|---|
| `models.py`, `cache.py`, `factory.py`, `interface.py`, `tickers.py`, `seed_prices.py`, `__init__.py` | 100% | |
| `massive_client.py` | 99% | L80: the log line when a snapshot has no price |
| `simulator.py` | 99% | L151: the duplicate guard in `_add_ticker_internal` |
| `stream.py` | **33%** | The whole route and generator (L26–48, L62–87) |

Manual checks, using throwaway scripts in the session scratchpad:

| Check | Result |
|---|---|
| Live SSE via uvicorn and `curl` | Correct. The stream starts with `retry: 1000`, then sends one batched `data:` event every ~500 ms with every PLAN.md §6 field, including `open_price` and `session_change_percent`. |
| SIGTERM to uvicorn with one SSE client connected | **The server did not exit.** The log stopped at `Waiting for connections to close` and the process was still alive after 15 s. |
| `create_stream_router()` called twice | Returns the **same** router object, which then has two `/api/stream/prices` routes |
| Cholesky decomposition with the 10 default tickers plus 40 unknown tickers | Works. The matrix stays positive definite. |
| Simulated one-hour move for AAPL over 200 seeded runs | Median \|move\| is **0.35% without events** and **6.7% with the default `event_probability=0.001`** |

---

## 3. Findings

### High

#### H1. Massive mode does nothing on a free key, and nothing says so

`MASSIVE_API.md` (from Massive's docs) says the snapshot endpoint returns **403 on the free Basic plan**. `MassiveDataSource` uses only that endpoint, so with a free key:

- every poll fails and is only logged, so the cache stays empty and every trade fails with "No price available";
- every `add_ticker()` raises `TickerError("Could not verify … right now")`, so the user **can never add a ticker**;
- the connection dot stays green, because the SSE connection itself works.

PLAN.md §6 assumes the free tier works ("Free tier (5 calls/min): poll every 15 seconds"). The README only says "Uses real market data". There is no `.env.example` yet. The planning docs suggest two answers, and neither has been done:

- `MARKET_INTERFACE.md` designs an **end-of-day fallback** (`get_grouped_daily_aggs` after the first 403).
- `MARKET_DATA_DESIGN.md` §1 recommends **documenting that a paid plan is needed**, after checking with a real key.

The code has never been run against the live API.

**Recommendation:** decide now. The cheapest fix is to document that a paid plan is needed (README, `.env.example`, PLAN.md §6) and log one clear `ERROR` on the first 403 that names the cause. The EOD fallback is worth building only if free-key users matter to the course.

### Medium

#### M1. Open SSE connections block graceful shutdown (reproduced)

`_generate_events` loops until `request.is_disconnected()` returns true, and a server shutdown never makes it true. Uvicorn waits for open connections before it runs the lifespan shutdown, so with a browser tab open:

- `docker compose down` waits for Docker's 10 s stop timeout and then sends SIGKILL, so `source.stop()` and any other lifespan cleanup never run;
- in local development, Ctrl+C hangs until it is pressed a second time.

**Fix (either):** start uvicorn with `--timeout-graceful-shutdown 2` in the Dockerfile `CMD` and in the documented dev command. Or end the generators from the app: set an `asyncio.Event` from a signal handler and have `_generate_events` check it. The flag is a one-line change and is enough here.

Also, `_generate_events` catches `asyncio.CancelledError` and does not re-raise it. Swallowing cancellation is an anti-pattern: it can hide a shutdown from Starlette. Log the error and re-raise it, or use `finally:` for the log line.

#### M2. `stream.py` has no tests, and the router bug from the design doc is still there

- `router = APIRouter(...)` is created at module level, and `create_stream_router()` adds the route to it on every call. I confirmed that two calls give one router with a duplicate route. This is bug #5 in `MARKET_DATA_DESIGN.md` §1, and the previous review also flagged it. **Fix:** create the router inside the factory.
- Coverage is 33%. `MARKET_DATA_DESIGN.md` §13 specifies a `test_stream.py` that drives the generator directly with a fake request, which avoids `TestClient`'s problem with endless responses. It has not been written. At minimum it should test: the `retry` line comes first; one event is sent per version change; nothing is sent when the version has not changed; nothing is sent when the cache is empty; and the generator stops on disconnect.

#### M3. `on_tick` behavior differs between sources and from the design

`MARKET_DATA_DESIGN.md` §6 says `on_tick` "also runs after a failed Massive poll and when no tickers are tracked, so the P&L chart has no gaps", and wraps the call in a base-class `_notify_tick()` so it is handled the same way everywhere. The code does something else:

| Case | Simulator | Massive |
|---|---|---|
| Normal cycle | Called | Called |
| Poll fails | n/a | **Not called** (and `test_failed_poll_does_not_tick` asserts this) |
| No tickers tracked | Called (`step()` returns `{}`) | **Not called** (`_poll_once` returns early) |
| Callback raises | Logged as "Simulator step failed" | Logged as "Massive poll failed" |

The effects: in Massive mode the P&L chart gets no snapshots during an API outage, or for a user who has an empty watchlist and holds cash only. Errors from the callback are also logged as data-source failures, which will mislead whoever debugs the snapshot code.

**Fix:** move the guarded call into `MarketDataSource._notify_tick()` as the design describes. Call it at the end of every cycle in both sources, whatever the outcome, and invert the Massive test.

#### M4. SSE sends an event on every cache write, even when nothing changed

PLAN.md §6 says the stream sends an event "**only if any price has changed** (cache version counter)". `PriceCache.update()` increases `version` on every write. With the simulator this hardly matters, because almost every tick moves some price. In Massive mode, every poll sends a full event even when no price moved. Each such write also sets `previous_price` to the current price, so `direction` becomes `flat` and the last real change is lost. `MARKET_DATA_DESIGN.md` §4 specifies the fix and its tests: increase `version` only when the rounded price differs. It also says `remove()` should increase `version`, which it does not do today, so a removed ticker stays in what the client sees until the next price change.

#### M5. Massive ticker validation rejects some valid symbols

`add_ticker()` treats "no row in the snapshot" as "Unknown ticker". `MASSIVE_API.md` notes that snapshot data is cleared nightly before 9 PM ET, so "a valid but quiet ticker can … be missing". In that window a real symbol gets a 400 "Unknown ticker". `MARKET_INTERFACE.md` designs a second check with `get_previous_close_agg` for this case. Rejecting a ticker during an API outage ("Could not verify…") is a reasonable choice that matches PLAN.md. It differs from `MARKET_INTERFACE.md`, which accepts the ticker, so one of the two should be updated.

There is also a small race: if `remove_ticker(X)` runs while `add_ticker(X)` is waiting on its HTTP call, the add then appends X again. The watchlist routes should serialize changes per ticker, or simply accept this edge case.

#### M6. The planning docs disagree with the code and with each other

Agents treat `planning/` as the shared contract, so stale docs will produce wrong code downstream.

| Doc | Stale content |
|---|---|
| `MARKET_DATA_SUMMARY.md` | "73 tests", "6 test modules", "8 modules", "all issues resolved". The `PriceUpdate` description has no `open_price`. The usage example has no `on_tick` and no `TickerError`. Lists `test_massive.py` as 56% covered with mocks. |
| `MARKET_INTERFACE.md` | Its "Status" table says the Massive rewrite, `open_price`, `on_tick` and validation are "not in the code yet". It names `UnknownTickerError`, but the code has `TickerError`. It gives a 5 s poll interval, but the code uses 15 s. It says "sources expect clean input", but the sources normalize. It shows an EOD fallback that does not exist. |
| `MARKET_SIMULATOR.md` | "The only missing part is the `on_tick` callback". That has now been built. |
| `MARKET_DATA_DESIGN.md` | "have **not** been applied to `backend/`". Most of it has, with differences (M2–M5, L1). |
| `backend/CLAUDE.md` | The `PriceUpdate` field list has no `open_price` or `session_change_percent`. It shows `create_market_data_source(cache)` without `on_tick`. |

**Recommendation:** make `MARKET_DATA_DESIGN.md` the single target spec, cut `MARKET_INTERFACE.md` down to the public API or archive it, and rewrite `MARKET_DATA_SUMMARY.md` and `backend/CLAUDE.md` against the code as it is.

### Low

- **L1. `PriceUpdate.open_price` is optional.** When it is `None`, `session_open` silently falls back to `previous_price`, so a caller that forgets it gets a wrong but plausible "Chg %". The design makes it required for this reason ("forgetting it should fail, not show 0%"). Only `PriceCache` builds `PriceUpdate`s, so making it required costs little.
- **L2. Timestamps.** `PriceCache.update` uses `timestamp or time.time()`, which treats `0.0` as missing; use `is None`. `MassiveDataSource` drops the provider timestamps and stamps poll time instead. That is fine for sparklines, but should be documented, because PLAN.md calls `timestamp` the time of the price.
- **L3. Where tickers get normalized is inconsistent.** `add_ticker`/`remove_ticker` normalize, but `start()` does not, so a lowercase ticker from the DB would be tracked as-is. `remove_ticker("brk.b")` raises `TickerError`, which a `DELETE /api/watchlist/{ticker}` route would have to turn into 400 or 404. Pick one rule, either "routes normalize, sources trust" (the design) or "sources normalize everything including `start()`", and document it in `interface.py`.
- **L4. Random events dominate how far the simulator moves, and they pull prices down slightly.** Measured median one-hour move: 0.35% from GBM alone, 6.7% with events. A symmetric multiplicative shock `×(1 ± s)` has an expected log of about −s²/2, which is about −0.45% per hour per ticker at the defaults. Over a long demo session prices drift away from their seeds, and the P&L chart becomes mostly noise from events. Consider `event_probability≈0.0002` or a log-symmetric shock (`×exp(±s)`). `MARKET_SIMULATOR.md` already discusses this trade-off.
- **L5. No SSE heartbeat.** In Massive mode the stream is silent for 15 s at a time, and for good if the API is down. That is fine locally, but some proxies and cloud load balancers close idle streams. A `: ping\n\n` comment every 15 s is cheap insurance for the App Runner stretch goal. The `Connection: keep-alive` response header is hop-by-hop and does nothing, so it can be removed.
- **L6. Dependencies.** `rich` is a runtime dependency but is used only by `market_data_demo.py`, so it adds weight to the Docker image; move it to the `dev` extra. `massive>=1.0.0` is too loose: the code relies on how 2.2.0 behaves (`retries`, `base`, the string market type that avoids the enum URL bug). Use `massive>=2.2,<3`.
- **L7. Test hygiene.** Run `ruff format` on the 3 files. The `event_loop_policy` fixture in `conftest.py` is redundant, and `DefaultEventLoopPolicy` is deprecated in Python 3.14. `@pytest.mark.asyncio` on `TestSimulatorDataSource` is redundant under `asyncio_mode = "auto"`. Several tests reach into private attributes (`_cholesky`, `_tickers`, `_client`, `_on_tick`, `_interval`). A few simulator-source tests depend on sleep timing; they were stable over 5 runs but could flake on a loaded CI runner, so prefer counting `on_tick` calls (as the design suggests). Two items from the earlier review are still open: no test of the full 10-ticker correlation matrix (I checked it by hand, and it is fine) and no concurrent-writer test for `PriceCache`.
- **L8. Small items.** `MassiveDataSource.start()` logs `len(tickers)` before removing duplicates. `test_prices_rounded_to_two_decimals` checks rounding by inspecting `str(price)`; `round(p, 2) == p` is simpler and clearer.

---

## 4. What Is Done Well

- **A clean split between sources and consumers.** Both sources push into `PriceCache`, and everything downstream reads only the cache, so a slow API call never blocks a request.
- **Massive tests that would catch real bugs.** `test_massive.py` runs the real `RESTClient` against a local fake that serves the API's raw JSON and returns 404 for any other path. It covers the price fallback chain, 401/403/429/500 handling with exactly one request each (`retries=0`), validation of unknown tickers and outages, the removed-during-poll race (using a gated server response), and the poll loop with `on_tick`.
- **Careful details:** `retries=0` so a 429 does not use up the quota; the string `"stocks"` that avoids the client's enum URL bug; skipping tickers removed during an in-flight poll; never calling the snapshot endpoint with an empty ticker list, which would return the whole market; and no fallback to the simulator when the key is bad, so fake prices never look real.
- **Simulator:** correct GBM with Itô drift correction; unrounded internal prices, so small moves are not lost to rounding; Cholesky-correlated moves; the cache is seeded before the first step, so `open_price` is exactly the seed price; and both loops survive exceptions.
- **`tickers.py`** is small and correct (`fullmatch` on `[A-Z]{1,5}` after trim and uppercase), and `TickerError` messages are safe to return to the user.
- The SSE wire format matches PLAN.md §6 exactly.

---

## 5. Notes for the API / Integration Agent

These are not defects in the market module, but they are easy to get wrong when building on it:

1. Catch `TickerError` from `normalize_ticker()` and `source.add_ticker()` and return `HTTPException(400, str(e))`. In chat, put `str(e)` in the action's `error`.
2. Call `source.remove_ticker()` only when the user holds no position in the ticker (PLAN.md §6), and call it when a sell closes a position on a ticker that is not on the watchlist.
3. Read trade prices with `cache.get_price()`. `None` means 400 "No price available for X yet…".
4. Start the source with watchlist ∪ positions in `lifespan`, and pass `on_tick` for the 30 s snapshot recorder. Keep the callback fast, because it runs on the event loop.
5. A restart resets every simulated price to its seed, but average costs persist, so unrealized P&L jumps after each restart. This is expected; mention it in the README.
6. Add `--timeout-graceful-shutdown` to the uvicorn command (M1).

---

## 6. Suggested Order of Fixes

1. M2: create the router inside `create_stream_router()` and add `test_stream.py`.
2. M3: add `_notify_tick()` to the base class and call it every cycle in both sources.
3. M1: add the shutdown timeout flag, and re-raise `CancelledError`.
4. M4: increase `version` only on a real price change, and on `remove()`.
5. H1: decide on free-tier Massive (document a paid plan or build the EOD fallback), and if possible check against a real key.
6. M6: bring the planning docs and `backend/CLAUDE.md` in line with the code.
7. The Low items, as time allows. L6 (dependencies) and L7 (formatting) take minutes.
