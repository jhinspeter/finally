"""The LLM call (LiteLLM -> OpenRouter -> Cerebras) and its deterministic mock."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading

from .models import ChatReply

logger = logging.getLogger(__name__)

MODEL = "openrouter/openai/gpt-oss-120b"
EXTRA_BODY = {"provider": {"order": ["cerebras"]}}
TIMEOUT_SECONDS = 30


def is_mock() -> bool:
    return os.environ.get("LLM_MOCK", "").strip().lower() == "true"


def is_configured() -> bool:
    return bool(os.environ.get("OPENROUTER_API_KEY", "").strip())


async def complete(messages: list[dict]) -> str | None:
    """Return the raw content of the LLM's reply. Raises on any failure, including a timeout."""
    # Off the event loop, because the first import of litellm takes seconds. If the preload is
    # still running, Python's import lock makes this wait for it.
    acompletion = await asyncio.to_thread(_load_acompletion)
    async with asyncio.timeout(TIMEOUT_SECONDS):
        response = await acompletion(
            model=MODEL,
            messages=messages,
            response_format=ChatReply,
            reasoning_effort="low",
            extra_body=EXTRA_BODY,
        )
    return response.choices[0].message.content


def preload() -> None:
    """Start importing litellm in the background, so that the first chat message is not slowed down.

    Does nothing if the LLM will not be called. A daemon thread never delays shutdown.
    """
    if not is_mock() and is_configured():
        threading.Thread(target=_preload, name="litellm-preload", daemon=True).start()


def _preload() -> None:
    try:
        _load_acompletion()
    except Exception:
        logger.exception("Could not preload litellm")


def _load_acompletion():
    import litellm

    litellm.suppress_debug_info = True  # No help banner on stdout when a call fails
    return litellm.acompletion


def mock_complete(user_message: str) -> str:
    """Same return value as `complete`, chosen by the first matching word (PLAN.md Section 10)."""
    text = user_message.lower()
    if "buy" in text:
        reply = {
            "message": "Mock: buying 1 share of AAPL.",
            "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 1}],
        }
    elif "sell" in text:
        reply = {
            "message": "Mock: selling 1 share of AAPL.",
            "trades": [{"ticker": "AAPL", "side": "sell", "quantity": 1}],
        }
    elif "watch" in text:
        reply = {
            "message": "Mock: adding PYPL to your watchlist.",
            "watchlist_changes": [{"ticker": "PYPL", "action": "add"}],
        }
    else:
        reply = {"message": "Mock: I am FinAlly, your AI trading assistant."}
    return json.dumps(reply)
