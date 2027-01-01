# Team Contract

Interfaces and file ownership for the parallel build. `PLAN.md` defines behavior; this file defines
the seams between components. If a seam must change, message the teammates affected and the lead.

## Ownership

Everyone works in the same working tree. Edit only what you own; ask the owner for anything else.
Do not commit, switch branches, stash or reset: the lead handles git.

| Teammate | Owns |
|---|---|
| `database-engineer` | `backend/app/db/`, `backend/tests/db/` |
| `backend-engineer` | `backend/app/main.py`, `backend/app/services/`, `backend/app/routes/`, `backend/tests/services/`, `backend/tests/routes/`, `backend/tests/conftest.py`, `backend/CLAUDE.md`, `backend/README.md`, `backend/pyproject.toml`, `backend/uv.lock` |
| `llm-engineer` | `backend/app/chat/`, `backend/tests/chat/` |
| `frontend-engineer` | `frontend/` |
| `devops-engineer` | `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `.env.example`, `.gitignore`, `db/.gitkeep`, `scripts/`, root `README.md`, `test/docker-compose.test.yml` |
| `integration-tester` | `test/` (except `docker-compose.test.yml`) |
| lead | `planning/` |

`backend/app/market/` is complete; do not change it without asking the lead.
`python-dotenv`, `litellm` and `httpx` (dev) are already in `pyproject.toml`.

## Paths and environment

- `FINALLY_DB_PATH` (optional): SQLite file. Default `<project root>/db/finally.db`.
- Static files: `main.py` serves `backend/static/` if it exists, else `frontend/out/`. If neither
  exists, the API still runs.
- In Docker the project root is `/app`: code in `/app/backend`, static export in
  `/app/backend/static`, volume at `/app/db`. The package must stay editable or run from source,
  because paths are derived from `__file__`.
- Ports for local runs: backend 8101, LLM 8102, frontend 8103 (dev server 3000), E2E 8100.
  Use a temporary `FINALLY_DB_PATH` for each and stop your servers when done.

## Concurrency model

One `sqlite3` connection per app, used only on the event loop. Routes are `async def`, DB calls are
synchronous and short. A read-check-write sequence with no `await` inside is therefore atomic
between requests; never `await` inside a transaction.

## `app.db` (synchronous, rows returned as plain dicts)

```python
connect(path: str | Path | None = None) -> sqlite3.Connection
    # Resolves the path, creates the parent dir, the schema and seed data if missing. Accepts ":memory:".
    # check_same_thread=False. Seeding happens only when the profile row is missing, so a watchlist
    # the user emptied stays empty.
transaction(conn)                 # context manager: commit on success, roll back on exception
# Write functions never commit by themselves; callers wrap them in transaction(conn).

get_cash(conn) -> float
set_cash(conn, amount)
list_watchlist(conn) -> list[dict]            # {"ticker", "added_at"}, in insertion order
get_watchlist_entry(conn, ticker) -> dict | None
add_watchlist_entry(conn, ticker) -> dict     # idempotent, returns the existing or new entry
remove_watchlist_entry(conn, ticker) -> bool  # False if it was not there
list_positions(conn) -> list[dict]            # {"ticker", "quantity", "avg_cost", "updated_at"}
get_position(conn, ticker) -> dict | None
upsert_position(conn, ticker, quantity, avg_cost)
delete_position(conn, ticker)
insert_trade(conn, ticker, side, quantity, price) -> dict   # the API trade object
list_trades(conn, limit=100) -> list[dict]                  # newest first
insert_snapshot(conn, total_value)
list_snapshots(conn, since: datetime) -> list[dict]         # {"total_value", "recorded_at"}, oldest first
get_last_snapshot_time(conn) -> datetime | None             # timezone-aware UTC
insert_chat_message(conn, role, content, actions: dict | None = None) -> dict  # the API message object
list_chat_messages(conn, limit=50) -> list[dict]            # the last `limit`, oldest first; actions decoded
```

All functions take a trailing `user_id="default"` keyword. Tickers arrive already normalized.
`avg_cost` is stored unrounded to avoid drift, and rounded to 2 decimals in API responses; cash is rounded to 2.

## `app.services` (used by the routes and by the chat)

```python
class TradingError(Exception)      # message is safe for users; routes map it to 400
class NotFoundError(Exception)     # routes map it to 404

class TradingService:
    def __init__(self, conn, cache: PriceCache, source: MarketDataSource)
    def get_portfolio(self) -> dict                          # GET /api/portfolio shape
    async def execute_trade(self, ticker: str, side: str, quantity: float) -> dict
        # {"trade": {...}, "portfolio": {...}}; raises TradingError or TickerError
    def get_watchlist(self) -> list[dict]
    async def add_to_watchlist(self, ticker: str) -> dict    # raises TickerError
    async def remove_from_watchlist(self, ticker: str) -> None  # raises NotFoundError or TickerError
    def record_snapshot_if_due(self) -> None                 # the on_tick callback
```

Trades in `trade.quantity` report the quantity really filled, including a swept residual.

## `app.chat`

```python
create_chat_router(conn, service: TradingService, cache: PriceCache) -> APIRouter
    # GET and POST /api/chat. main.py only includes it.
```

Environment variables are read per request, not at import.

## Frontend `data-testid` values (used by the E2E tests)

| Element | `data-testid` |
|---|---|
| Header: total value, cash, connection dot | `total-value`, `cash-balance`, `connection-status` (with `data-status="connected\|reconnecting\|disconnected"`) |
| Watchlist panel, row, price, remove button | `watchlist`, `watchlist-row-AAPL`, `watchlist-price-AAPL`, `watchlist-remove-AAPL` |
| Add ticker input, button, error | `watchlist-add-input`, `watchlist-add-button`, `watchlist-error` |
| Main chart (shows the selected ticker) | `main-chart` (with `data-ticker`) |
| Trade bar | `trade-ticker`, `trade-quantity`, `trade-buy`, `trade-sell`, `trade-error` |
| Positions table, row, quantity cell | `positions-table`, `position-row-AAPL`, `position-quantity-AAPL` |
| Heatmap, P&L chart | `heatmap`, `pnl-chart` |
| Chat panel, input, send, loading | `chat-panel`, `chat-input`, `chat-send`, `chat-loading` |
| Chat message, inline action | `chat-message-user`, `chat-message-assistant`, `chat-action` (with `data-status="executed\|failed"`) |

Money is displayed as `$10,000.00`.

## Done means

Unit tests pass, `ruff check` and `ruff format --check` (Python) or lint, type check and build
(frontend) are clean, and the final report says what was verified by running it and what was not.
