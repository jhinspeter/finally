"""POST and GET /api/chat."""

import asyncio

import pytest

from app import db
from app.chat import llm
from app.chat.models import ChatReply
from app.chat.router import FAILED, NOT_CONFIGURED

from .conftest import API_KEY

NO_ACTIONS = {"trades": [], "watchlist_changes": []}


async def send(chat, message):
    response = await chat.client.post("/api/chat", json={"message": message})
    assert response.status_code == 200, response.text
    return response.json()


class TestMockMode:
    async def test_buy_then_sell(self, chat):
        reply = await send(chat, "Please BUY and sell something")
        assert reply["role"] == "assistant"
        assert reply["content"] == "Mock: buying 1 share of AAPL."
        trade = {"ticker": "AAPL", "side": "buy", "quantity": 1.0}
        assert reply["actions"] == {
            "trades": [trade | {"status": "executed", "price": 100.0}],
            "watchlist_changes": [],
        }
        assert db.get_cash(chat.conn) == 9900.0

        reply = await send(chat, "sell it")
        assert reply["content"] == "Mock: selling 1 share of AAPL."
        assert reply["actions"]["trades"][0]["status"] == "executed"
        assert db.list_positions(chat.conn) == []

    async def test_failed_trade_is_reported(self, chat):
        [trade] = (await send(chat, "sell"))["actions"]["trades"]
        assert trade["status"] == "failed"
        assert trade["error"] == "Insufficient shares"
        assert "price" not in trade

    async def test_watch(self, chat):
        reply = await send(chat, "watch PayPal")
        assert reply["content"] == "Mock: adding PYPL to your watchlist."
        assert reply["actions"]["watchlist_changes"] == [
            {"ticker": "PYPL", "action": "add", "status": "executed"}
        ]
        assert db.get_watchlist_entry(chat.conn, "PYPL")

    async def test_anything_else(self, chat):
        reply = await send(chat, "hello")
        assert reply["content"] == "Mock: I am FinAlly, your AI trading assistant."
        assert reply["actions"] == NO_ACTIONS


class TestStorage:
    async def test_history(self, chat):
        assert (await chat.client.get("/api/chat")).json() == []
        reply = await send(chat, "  hello ")
        user, assistant = (await chat.client.get("/api/chat")).json()
        assert (user["role"], user["content"], user["actions"]) == ("user", "hello", None)
        assert assistant == reply

    async def test_history_is_limited_to_50(self, chat):
        for i in range(30):
            await send(chat, f"hello {i}")
        history = (await chat.client.get("/api/chat")).json()
        assert len(history) == 50
        assert history[0]["content"] == "hello 5"

    @pytest.mark.parametrize("message", ["", "  \n"])
    async def test_blank_message(self, chat, message):
        response = await chat.client.post("/api/chat", json={"message": message})
        assert response.status_code == 400
        assert response.json() == {"detail": "Message cannot be empty"}
        assert db.list_chat_messages(chat.conn) == []


class TestLlmCall:
    async def test_arguments(self, chat, llm_calls):
        await send(chat, "hello")
        [call] = llm_calls.calls
        assert call["model"] == "openrouter/openai/gpt-oss-120b"
        assert call["extra_body"] == {"provider": {"order": ["cerebras"]}}
        assert call["response_format"] is ChatReply
        assert call["reasoning_effort"] == "low"

    def test_schema_requires_every_field(self):
        # Strict structured outputs reject optional fields
        schema = ChatReply.model_json_schema()
        for model in (schema, *schema["$defs"].values()):
            assert set(model["required"]) == set(model["properties"])

    async def test_prompt_has_context_and_history_without_duplicates(self, chat, llm_calls):
        await chat.service.execute_trade("AAPL", "buy", 3)
        for i in range(11):
            await send(chat, f"question {i}")
        messages = llm_calls.calls[-1]["messages"]
        assert len(messages) == 22  # system, 20 of history, the new message
        assert messages[0]["role"] == "system"
        assert '"quantity": 3.0' in messages[0]["content"]
        assert '{"ticker": "NFLX", "price": 100.0' in messages[0]["content"]
        assert messages[1] == {"role": "user", "content": "question 0"}
        assert messages[-2] == {"role": "assistant", "content": "Hi"}
        assert [m["content"] for m in messages].count("question 10") == 1
        assert messages[-1] == {"role": "user", "content": "question 10"}

    async def test_next_prompt_mentions_failed_actions(self, chat, llm_calls):
        llm_calls.reply = {
            "message": "Bought",
            "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 500}],
        }
        await send(chat, "go")
        await send(chat, "why did it fail?")
        assert "Insufficient cash" not in llm_calls.calls[0]["messages"][0]["content"]
        assert "Insufficient cash" in llm_calls.calls[1]["messages"][0]["content"]


class TestActions:
    async def test_each_action_is_independent(self, chat, llm_calls):
        llm_calls.reply = {
            "message": "On it",
            "trades": [
                {"ticker": "TSLA", "side": "buy", "quantity": 500},
                {"ticker": "AAPL", "side": "hold", "quantity": 1},
                {"ticker": "$$$", "side": "buy", "quantity": 1},
                "nonsense",
                {"ticker": " aapl ", "side": "buy", "quantity": 2.005},
            ],
            "watchlist_changes": [
                {"ticker": "ZZZ", "action": "remove"},
                {"ticker": "AAPL"},
                {"ticker": "pypl", "action": "add"},
            ],
        }
        reply = await send(chat, "go")
        assert reply["content"] == "On it"
        trades = reply["actions"]["trades"]
        assert [t.get("error") for t in trades] == [
            "Insufficient cash",
            "Invalid trade request",
            "Invalid ticker: $$$",
            "Invalid trade request",
            None,
        ]
        assert trades[4]["ticker"] == "AAPL"
        assert trades[4]["status"] == "executed"
        assert trades[4]["quantity"] == db.get_position(chat.conn, "AAPL")["quantity"]
        changes = reply["actions"]["watchlist_changes"]
        assert [c["status"] for c in changes] == ["failed", "failed", "executed"]
        assert changes[0]["error"] == "ZZZ is not on the watchlist"
        assert changes[2]["ticker"] == "PYPL"

    async def test_trades_run_before_watchlist_changes(self, chat, llm_calls):
        # Trading an untracked ticker watches it, so the removal only works afterwards
        llm_calls.reply = {
            "message": "ok",
            "watchlist_changes": [{"ticker": "PYPL", "action": "remove"}],
            "trades": [{"ticker": "PYPL", "side": "buy", "quantity": 1}],
        }
        actions = (await send(chat, "go"))["actions"]
        assert actions["trades"][0]["status"] == "executed"
        assert actions["watchlist_changes"][0]["status"] == "executed"
        assert db.get_watchlist_entry(chat.conn, "PYPL") is None
        assert db.get_position(chat.conn, "PYPL")

    async def test_reports_the_quantity_really_sold(self, chat, llm_calls):
        await chat.service.execute_trade("AAPL", "buy", 1.05)
        llm_calls.reply = {
            "message": "ok",
            "trades": [{"ticker": "AAPL", "side": "sell", "quantity": 1}],
        }
        [trade] = (await send(chat, "go"))["actions"]["trades"]
        assert trade["quantity"] == 1.05

    async def test_non_finite_quantity(self, chat, llm_calls):
        llm_calls.reply = (
            '{"message": "ok", "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 1e999}]}'
        )
        [trade] = (await send(chat, "go"))["actions"]["trades"]
        assert trade["error"] == "Invalid trade request"

    async def test_unexpected_error_keeps_the_rest(self, chat, llm_calls, monkeypatch):
        async def explode(*args):
            raise RuntimeError("internal detail")

        monkeypatch.setattr(chat.service, "execute_trade", explode)
        llm_calls.reply = {
            "message": "ok",
            "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 1}],
            "watchlist_changes": [{"ticker": "PYPL", "action": "add"}],
        }
        reply = await send(chat, "go")
        assert reply["actions"]["trades"][0]["error"] == "Something went wrong, please try again"
        assert reply["actions"]["watchlist_changes"][0]["status"] == "executed"
        assert len(db.list_chat_messages(chat.conn)) == 2


class TestFailures:
    async def check_failed(self, chat, text):
        reply = await send(chat, "buy AAPL")
        assert reply["content"] == text
        assert reply["actions"] == NO_ACTIONS
        assert [m["role"] for m in db.list_chat_messages(chat.conn)] == ["user", "assistant"]
        assert db.list_trades(chat.conn) == []

    @pytest.mark.parametrize("key", [None, "", " "])
    async def test_missing_key(self, chat, llm_calls, monkeypatch, key):
        if key is None:
            monkeypatch.delenv("OPENROUTER_API_KEY")
        else:
            monkeypatch.setenv("OPENROUTER_API_KEY", key)
        await self.check_failed(chat, NOT_CONFIGURED)
        assert llm_calls.calls == []

    async def test_provider_error_is_not_leaked(self, chat, llm_calls, caplog):
        llm_calls.reply = RuntimeError(f"401 for {API_KEY}")
        await self.check_failed(chat, FAILED)
        assert "RuntimeError" in caplog.text
        assert API_KEY not in caplog.text

    @pytest.mark.parametrize("content", [None, "not json", '{"trades": []}'])
    async def test_unusable_reply(self, chat, llm_calls, content):
        llm_calls.reply = content
        await self.check_failed(chat, FAILED)

    async def test_timeout(self, chat, llm_calls, monkeypatch):
        import litellm

        async def hang(**kwargs):
            await asyncio.sleep(60)

        monkeypatch.setattr(litellm, "acompletion", hang)
        monkeypatch.setattr(llm, "TIMEOUT_SECONDS", 0.01)
        await self.check_failed(chat, FAILED)
