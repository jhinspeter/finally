"""Chat endpoints."""

from __future__ import annotations

import logging
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import db
from app.market import PriceCache
from app.services import TradingService

from . import llm
from .actions import execute_actions
from .models import ParsedReply, parse_reply
from .prompt import build_messages

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 50  # Messages returned by GET /api/chat
CONTEXT_LIMIT = 20  # Messages sent to the LLM

NOT_CONFIGURED = "AI chat is not configured. Add OPENROUTER_API_KEY to your .env file and restart."
FAILED = "Sorry, I couldn't process that request. Please try again."


class ChatRequest(BaseModel):
    message: str


def create_chat_router(
    conn: sqlite3.Connection, service: TradingService, cache: PriceCache
) -> APIRouter:
    router = APIRouter(prefix="/api/chat", tags=["chat"])

    @router.get("")
    async def get_history() -> list[dict]:
        return db.list_chat_messages(conn, limit=HISTORY_LIMIT)

    @router.post("")
    async def send_message(request: ChatRequest) -> dict:
        user_message = request.message.strip()
        if not user_message:
            raise HTTPException(status_code=400, detail="Message cannot be empty")

        reply = await get_reply(user_message)
        actions = await execute_actions(service, reply)
        # Stored together, so that two simultaneous chats cannot interleave.
        with db.transaction(conn):
            db.insert_chat_message(conn, "user", user_message)
            return db.insert_chat_message(conn, "assistant", reply.message, actions)

    async def get_reply(user_message: str) -> ParsedReply:
        """Ask the LLM. Any failure becomes a friendly reply without actions."""
        if llm.is_mock():
            return parse_reply(llm.mock_complete(user_message))
        if not llm.is_configured():
            return ParsedReply(message=NOT_CONFIGURED)
        history = db.list_chat_messages(conn, limit=CONTEXT_LIMIT)
        messages = build_messages(service, cache, history, user_message)
        try:
            return parse_reply(await llm.complete(messages))
        except Exception as exc:
            # Only the type: provider errors can echo request details, including the key.
            logger.error("LLM request failed: %s", type(exc).__name__)
            return ParsedReply(message=FAILED)

    return router
