# FinAlly — AI Trading Workstation

A Bloomberg-style trading terminal with an AI copilot: live streaming prices, a simulated $10,000 portfolio, and a chat assistant that can analyze positions and place trades. Built by coding agents as the capstone of an agentic AI coding course.

> **Status:** in progress. The market data component (`backend/app/market/`) is complete, reviewed and tested (129 tests, 99% coverage). The API, database, frontend, AI chat and Docker setup are specified in [planning/PLAN.md](planning/PLAN.md) but not built yet. See [Section 14 of the plan](planning/PLAN.md#14-project-status) for details.

## Quick Start

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+. No API keys are needed.

Run the market simulator as a live terminal dashboard (60 seconds, or until Ctrl+C):

```bash
cd backend
uv sync --extra dev
uv run --extra dev market_data_demo.py
```

Sudden 2–5% jumps are rare by default (about one every 100 seconds). Add `--event-probability 0.02` to see them often, or `--duration 20` for a shorter run.

Run the tests, linter and formatter check:

```bash
cd backend
uv run --extra dev pytest
uv run --extra dev ruff check .
uv run --extra dev ruff format --check .
```

## Planned Architecture

A single Docker container serving everything on port 8000:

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

Set these in a `.env` file in the project root (gitignored). None are needed for the demo above.

| Variable | Purpose |
|---|---|
| `OPENROUTER_API_KEY` | Enables AI chat (planned) |
| `MASSIVE_API_KEY` | Uses real market data; needs a paid Massive plan (see above). Leave unset for the simulator. |
| `LLM_MOCK` | `true` returns fixed AI responses for testing (planned) |

## Project Layout

- `backend/` — Python backend ([details](backend/README.md))
- `planning/` — project spec ([PLAN.md](planning/PLAN.md)), the [market data summary](planning/MARKET_DATA_SUMMARY.md) and the [market data review](planning/MARKET_DATA_REVIEW.md)
- `.github/workflows/` — Claude Code workflows: an automated review of each pull request (posted as a PR comment), and replies to `@claude` mentions in issues and pull requests

## License

[MIT](LICENSE)
