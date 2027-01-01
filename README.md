# FinAlly — AI Trading Workstation

A Bloomberg-style trading terminal with an AI copilot: live streaming prices, a simulated $10,000 portfolio, and a chat assistant that can analyze positions and place trades. Built by coding agents as the capstone of an agentic AI coding course.

## Quick Start

Requires [Docker](https://docs.docker.com/get-docker/) with Compose 2.24 or later. No API keys are needed. This works the same on macOS, Linux and Windows:

```bash
docker compose up -d --build   # start
docker compose down            # stop; your data is kept
```

Open **http://localhost:8000**. The first build takes a few minutes. Only this computer can open the app, because it has no login; to allow other devices on your network, change the port in `docker-compose.yml` to `"8000:8000"`.

To enable AI chat, copy `.env.example` to `.env`, add your [OpenRouter](https://openrouter.ai/keys) key and run the start command again. See [Configuration](#configuration).

On macOS and Linux, `scripts/finally.sh start` and `scripts/finally.sh stop` do the same. `start` also creates `.env` if it is missing and waits until the app is ready.

The portfolio, watchlist and chat history are kept in a Docker volume. To delete them and start again with $10,000, run `docker compose down -v`.

## Architecture

A single Docker container serves everything on port 8000:

| Layer | Technology |
|---|---|
| Frontend | Next.js, TypeScript, Tailwind (static export) |
| Backend | FastAPI, managed with `uv` |
| Live prices | Server-Sent Events, from a built-in simulator or the Massive (Polygon.io) API |
| Database | SQLite |
| AI chat | LiteLLM → OpenRouter (Cerebras) |

## Market Data

Prices come from a built-in simulator unless `MASSIVE_API_KEY` is set. The simulator needs no key and no network access. It moves the 10 default tickers twice a second, with correlated moves within sectors and an occasional sudden 2–5% jump, and it accepts any valid symbol (1–5 letters).

Real prices from Massive need a **paid** Massive stocks plan. The free plan has no access to snapshots, so a free key gives no prices at all: the backend logs one error explaining this. Leave the key unset unless you have a paid plan.

The details are in the [market data summary](planning/MARKET_DATA_SUMMARY.md) and [backend/CLAUDE.md](backend/CLAUDE.md).

## Configuration

Set these in a `.env` file in the project root (gitignored). All are optional. After a change, run `docker compose up -d` again.

| Variable | Purpose |
|---|---|
| `OPENROUTER_API_KEY` | Enables AI chat. Without it, the chat replies that it is not configured. |
| `MASSIVE_API_KEY` | Uses real market data; needs a paid Massive plan (see above). Leave empty for the simulator. |
| `LLM_MOCK` | `true` returns fixed AI responses for testing |

## Development

Without Docker, you need [uv](https://docs.astral.sh/uv/), Python 3.12+ and Node.js 20+. Build the frontend, then start the backend, which serves it at http://localhost:8000:

```bash
cd frontend
npm ci
npm run build
cd ../backend
uv run uvicorn app.main:app --port 8000 --timeout-graceful-shutdown 2
```

Here the database is the file `db/finally.db`, separate from the Docker volume.

Backend tests, linter and formatter check, from `backend/`:

```bash
uv run --extra dev pytest
uv run --extra dev ruff check .
uv run --extra dev ruff format --check .
```

Frontend tests, linter and type check, from `frontend/`:

```bash
npm test
npm run lint
npm run typecheck
```

End-to-end tests, in Docker with mocked AI and a throwaway database, from the project root:

```bash
docker compose -f test/docker-compose.test.yml up --build --exit-code-from playwright
docker compose -f test/docker-compose.test.yml down
```

They also run without Docker: see [test/README.md](test/README.md).

The market simulator also runs alone as a terminal dashboard, from `backend/`. Sudden jumps are rare by default; `--event-probability 0.02` shows them often:

```bash
uv run --extra dev market_data_demo.py
```

## Project Layout

- `frontend/` — Next.js app
- `backend/` — Python backend ([details](backend/README.md))
- `test/` — Playwright end-to-end tests
- `scripts/` — start/stop script
- `db/` — SQLite file for local runs without Docker
- `planning/` — project spec ([PLAN.md](planning/PLAN.md)), the [market data summary](planning/MARKET_DATA_SUMMARY.md) and the [market data review](planning/MARKET_DATA_REVIEW.md)
- `.github/workflows/` — Claude Code workflows: an automated review of each pull request (posted as a PR comment), and replies to `@claude` mentions in issues and pull requests

## License

[MIT](LICENSE)
