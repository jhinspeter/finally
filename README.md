# FinAlly — AI Trading Workstation

An AI-powered trading workstation: live market data streaming, a simulated $10k portfolio, and an LLM chat assistant that can analyze positions and execute trades. Built by coding agents as the capstone of an agentic AI coding course.

> **Status:** the market data component is complete (`backend/app/market/`). The rest of the platform is in progress — see `planning/PLAN.md`.

## Features

- Live prices over SSE with green/red flash animations and sparklines
- Simulated trading — market orders, instant fills, fractional shares
- Portfolio heatmap, P&L chart and positions table
- AI chat assistant that analyzes holdings and auto-executes trades and watchlist changes
- Dark, data-dense terminal aesthetic

## Architecture

One Docker container on port 8000:

- **Frontend**: Next.js + TypeScript + Tailwind (static export)
- **Backend**: FastAPI (Python, `uv`), SSE streaming
- **Database**: SQLite, lazily initialized and seeded
- **AI**: LiteLLM → OpenRouter (Cerebras), structured outputs
- **Market data**: built-in GBM simulator, or Massive (Polygon.io) API if a key is set

## Quick Start

Try the market data simulator (the part that exists today) as a live terminal dashboard:

```bash
cd backend
uv sync
uv run market_data_demo.py
```

**Planned** (once `.env.example`, `Dockerfile` and `docker-compose.yml` exist):

```bash
cp .env.example .env    # then add your OPENROUTER_API_KEY
docker compose up -d --build   # open http://localhost:8000
docker compose down            # data is kept in the finally-data volume
```

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `OPENROUTER_API_KEY` | For AI chat | OpenRouter API key; without it chat returns a "not configured" message |
| `MASSIVE_API_KEY` | No | Real market data; omit to use the simulator |
| `LLM_MOCK` | No | `true` for deterministic mock LLM responses (testing) |

## Development

```bash
cd backend
uv sync --extra dev   # includes pytest and ruff
uv run pytest
```

The API server (`uv run uvicorn app.main:app --reload`) will be available once `app/main.py` is built.

## Project Structure

```
finally/
├── frontend/    # Next.js static export
├── backend/     # FastAPI uv project (all code in app/)
├── planning/    # Specs and agent contracts (start with PLAN.md)
├── test/        # Playwright E2E tests
└── db/          # SQLite volume mount (runtime)
```

## License

See [LICENSE](LICENSE).
