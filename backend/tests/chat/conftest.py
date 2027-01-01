"""The chat router on a real in-memory database, TradingService and price cache."""

import json
from types import SimpleNamespace

import httpx
import litellm
import pytest
from fastapi import FastAPI

from app import db
from app.chat import create_chat_router
from app.market import PriceCache, normalize_ticker
from app.services import TradingService

API_KEY = "sk-or-secret"


class FakeSource:
    """Tracks tickers and prices every new one at $50."""

    def __init__(self, cache):
        self.cache = cache

    def get_tickers(self):
        return list(self.cache.get_all())

    async def add_ticker(self, ticker):
        self.cache.update(normalize_ticker(ticker), 50.0)

    async def remove_ticker(self, ticker):
        self.cache.remove(ticker)


@pytest.fixture
def chat(monkeypatch):
    """conn, cache, service and client, in mock mode."""
    monkeypatch.setenv("LLM_MOCK", "true")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    conn = db.connect(":memory:")
    cache = PriceCache()
    for entry in db.list_watchlist(conn):
        cache.update(entry["ticker"], 100.0)
    service = TradingService(conn, cache, FakeSource(cache))
    app = FastAPI()
    app.include_router(create_chat_router(conn, service, cache))
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
    yield SimpleNamespace(conn=conn, cache=cache, service=service, client=client)
    conn.close()


@pytest.fixture
def llm_calls(chat, monkeypatch):
    """Live mode with a fake `litellm.acompletion`. Set `reply` to a dict, a string or an
    exception; `calls` records the arguments."""
    monkeypatch.setenv("LLM_MOCK", "false")
    monkeypatch.setenv("OPENROUTER_API_KEY", API_KEY)
    state = SimpleNamespace(reply={"message": "Hi"}, calls=[])

    async def acompletion(**kwargs):
        state.calls.append(kwargs)
        if isinstance(state.reply, Exception):
            raise state.reply
        content = json.dumps(state.reply) if isinstance(state.reply, dict) else state.reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    monkeypatch.setattr(litellm, "acompletion", acompletion)
    return state
