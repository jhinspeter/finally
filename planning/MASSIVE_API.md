# Massive API (formerly Polygon.io)

How to get real-time and end-of-day prices for multiple US stocks from Massive.
[MARKET_INTERFACE.md](MARKET_INTERFACE.md) describes how FinAlly uses it.

Researched 2026-12-28 from the official docs and the source of the Python client version locked in `backend/uv.lock` (`massive` 2.2.0). The examples were run against a local fake server, **not the live API**, because no key was available. Points marked † are inferred.

## Basics

- **Name**: Polygon.io became Massive on 2025-10-30. Existing keys work, and `api.polygon.io` still runs alongside the new host.
- **Base URL**: `https://api.massive.com`
- **Auth**: `Authorization: Bearer <key>` header (the Python client does this) or `?apiKey=<key>`
- **Python client**: `massive`, already a backend dependency. It is synchronous, so call it with `asyncio.to_thread` in async code.

```python
from massive import RESTClient

client = RESTClient(api_key="your-key", retries=0)  # Or set MASSIVE_API_KEY and omit api_key
```

## What each plan can do

This decides which endpoint to use.

| Stocks plan | Requests | Snapshots | Price recency | `last_trade` in snapshot | Aggregates (bars) |
|---|---|---|---|---|---|
| Basic (free) | 5/minute | **No (403)** | End of day | – | Yes, 2 years |
| Starter | Unlimited | Yes | 15 min delayed | No, field omitted | Yes, 5 years |
| Developer | Unlimited | Yes | 15 min delayed | Yes | Yes, 10 years |
| Advanced | Unlimited | Yes | Real time | Yes, plus `last_quote` | Yes, all history |

- **A free key cannot get intraday prices.** It can only get end-of-day bars. FinAlly uses only the snapshot endpoint, so it **needs a paid plan**; with a free key it logs one error and shows no prices.
- Only Advanced (and Business) is truly real time.
- The request limit is counted per asset class, not per account.

## Which endpoint to use

| Need | Endpoint | Client method | Calls for N tickers |
|---|---|---|---|
| Latest price, many tickers | Full market snapshot | `get_snapshot_all` | 1 |
| End-of-day, many tickers | Daily market summary | `get_grouped_daily_aggs` | 1 (whole market) |
| Previous close, one ticker | Previous day bar | `get_previous_close_agg` | N |
| End-of-day with pre/after hours, one ticker | Daily ticker summary | `get_daily_open_close_agg` | N |
| History, one ticker | Custom bars | `get_aggs` / `list_aggs` | N |

## Latest prices for multiple tickers

`GET /v2/snapshot/locale/us/markets/stocks/tickers?tickers=AAPL,MSFT`

| Parameter | Notes |
|---|---|
| `tickers` | Comma-separated, case-sensitive. **Empty means the whole market**, so skip the call when there are no tickers. |
| `include_otc` | Default `false` |

```python
def latest_price(snap):
    """Best available price; which fields exist depends on the plan."""
    if snap.last_trade and snap.last_trade.price:
        return snap.last_trade.price
    if snap.min and snap.min.close:
        return snap.min.close
    return None


for snap in client.get_snapshot_all("stocks", ["AAPL", "MSFT"]):
    print(snap.ticker, latest_price(snap), snap.todays_change_percent)
```

Response (illustrative values, abridged):

```json
{
  "status": "OK",
  "count": 1,
  "tickers": [
    {
      "ticker": "AAPL",
      "todaysChange": 1.75,
      "todaysChangePerc": 0.92,
      "updated": 1766491200512000000,
      "day": {"o": 190.1, "h": 192.3, "l": 189.8, "c": 191.75, "v": 41200000, "vw": 191.02},
      "min": {"o": 191.7, "h": 191.8, "l": 191.6, "c": 191.74, "v": 52000, "av": 41200000, "t": 1766491200000},
      "prevDay": {"o": 189.0, "h": 190.9, "l": 188.4, "c": 190.0, "v": 50100000, "vw": 189.9},
      "lastTrade": {"p": 191.75, "s": 100, "t": 1766491200512000000, "x": 4, "c": [12], "i": "71675"}
    }
  ]
}
```

| JSON | Python attribute | Unit |
|---|---|---|
| `lastTrade.p` | `last_trade.price` | USD |
| `lastTrade.t` | `last_trade.sip_timestamp` | **nanoseconds**† |
| `min.c`, `min.t` | `min.close`, `min.timestamp` | USD, **milliseconds**† |
| `day.c`, `prevDay.c` | `day.close`, `prev_day.close` | USD |
| `todaysChangePerc` | `todays_change_percent` | percent |
| `updated` | `updated` | nanoseconds† |

Snapshot data is cleared daily before the overnight session opens at 9:00 PM ET (since 2026-12-06) and fills again as trades arrive. A valid but quiet ticker can therefore have no current price or be missing.

### Alternative: unified snapshot

`GET /v3/snapshot?ticker.any_of=AAPL,MSFT` covers all asset classes. It takes up to 250 tickers (251 returns 400), and `limit` defaults to 10. It has the same plan requirements. Unlike v2, it reports bad tickers explicitly, as a row with `"error": "NOT_FOUND"` inside a 200 response.

```python
for snap in client.list_universal_snapshots(ticker_any_of=["AAPL", "MSFT"], limit=250):
    print(snap.ticker, snap.error or snap.session.close)
```

FinAlly uses v2 because it needs only stocks, and one request returns every ticker without paging.

## End-of-day prices for multiple tickers

`GET /v2/aggs/grouped/locale/us/market/stocks/{date}` returns one bar for every US stock. It is available on every plan.

```python
wanted = {"AAPL", "MSFT"}
bars = client.get_grouped_daily_aggs("2026-12-23")
closes = {bar.ticker: bar.close for bar in bars if bar.ticker in wanted}
print(closes)
```

- The endpoint has no ticker filter, so filter the result yourself.
- `bars` is an empty list when there are no results. Expect this at weekends and on market holidays†, and step back a day.
- A date too recent for the plan returns 403 `NOT_AUTHORIZED`. Step back a day here too.
- Fields: `ticker` (`T`), `open`, `high`, `low`, `close`, `volume`, `vwap`, `timestamp` (`t`, milliseconds, **end** of the window).
- Prices are split-adjusted unless `adjusted=False`.

## Single-ticker endpoints

**Previous day bar**: `GET /v2/aggs/ticker/{ticker}/prev`. On every plan. An empty list means no data, which makes it a good check that a ticker exists.

```python
bars = client.get_previous_close_agg("AAPL")
print(bars[0].close if bars else "Unknown ticker")
```

**Daily ticker summary**: `GET /v1/open-close/{ticker}/{date}`. Adds pre-market and after-hours prices.

```python
day = client.get_daily_open_close_agg("AAPL", "2026-12-23")
print(day.open, day.close, day.pre_market, day.after_hours)
```

**Custom bars**: `GET /v2/aggs/ticker/{ticker}/range/{multiplier}/{timespan}/{from}/{to}`. `limit` defaults to 5,000 and has a maximum of 50,000. `timestamp` is in milliseconds, at the **start** of the window. Intervals without trades have no bar.

```python
for bar in client.get_aggs("AAPL", 1, "day", "2026-12-01", "2026-12-23"):
    print(bar.timestamp, bar.open, bar.high, bar.low, bar.close, bar.volume)
```

## Errors

| Status | Meaning | What the client raises |
|---|---|---|
| 403 `NOT_AUTHORIZED` | Endpoint or date not in the plan. Retrying won't help. | `massive.exceptions.BadResponse` |
| 429 | Over the request limit | `urllib3.exceptions.MaxRetryError`, **not** `BadResponse` |
| 500, 502, 503, 504 | Server error | `urllib3.exceptions.MaxRetryError` |
| Other non-200 | For example, a bad request or key | `BadResponse` |

`BadResponse` has no status attribute; its message is the response body. No key at all raises `AuthError` when the client is created.

```python
from massive.exceptions import BadResponse

try:
    client.get_snapshot_all("stocks", ["AAPL"])
except BadResponse as e:
    if "NOT_AUTHORIZED" in str(e):
        print("Plan does not include snapshots")
```

## Client pitfalls (2.2.0)

1. **Pass `"stocks"`, not `SnapshotMarketType.STOCKS`.** On Python 3.12 the enum gives the wrong URL, `/locale/global/markets/SnapshotMarketType.STOCKS/tickers`.
2. **`last_trade.timestamp` does not exist.** Use `sip_timestamp`, in nanoseconds.
3. **Fields the plan lacks are `None`**, so check `last_trade` before reading its price.
4. **The default `retries=3` also retries 429s**, so one rate-limited call uses four requests. Use `retries=0` in a polling loop.
5. **Timestamps mix units**: nanoseconds for trades, milliseconds for bars.

## Sources

- [Full market snapshot](https://massive.com/docs/rest/stocks/snapshots/full-market-snapshot), [unified snapshot](https://massive.com/docs/rest/stocks/snapshots/unified-snapshot)
- [Daily market summary](https://massive.com/docs/rest/stocks/aggregates/daily-market-summary), [previous day bar](https://massive.com/docs/rest/stocks/aggregates/previous-day-bar), [daily ticker summary](https://massive.com/docs/rest/stocks/aggregates/daily-ticker-summary), [custom bars](https://massive.com/docs/rest/stocks/aggregates/custom-bars)
- [REST quickstart](https://massive.com/docs/rest/quickstart), [request limits](https://massive.com/knowledge-base/article/what-is-the-request-limit-for-massives-restful-apis)
- [Snapshot fields by plan](https://massive.com/knowledge-base/article/does-polygon-have-an-endpoint-that-returns-the-latest-trades-quotes-and-aggregates-in-one-request), [snapshot ticker limit](https://massive.com/knowledge-base/article/what-is-the-max-number-of-tickers-i-can-pass-through-polygons-snapshot)
- [Rebrand announcement](https://massive.com/blog/polygon-is-now-massive), [Python client](https://github.com/massive-com/client-python)
