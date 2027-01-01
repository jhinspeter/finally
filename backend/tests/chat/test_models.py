import pytest

from app.chat.models import TradeRequest, WatchlistChange, parse_reply


def test_full_reply():
    reply = parse_reply(
        '{"message": "ok", "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 1.5}],'
        ' "watchlist_changes": [{"ticker": "PYPL", "action": "add"}]}'
    )
    assert reply.message == "ok"
    assert reply.trades == [TradeRequest(ticker="AAPL", side="buy", quantity=1.5)]
    assert reply.watchlist_changes == [WatchlistChange(ticker="PYPL", action="add")]


@pytest.mark.parametrize(
    "content",
    ['{"message": "ok"}', '{"message": "ok", "trades": null, "watchlist_changes": []}'],
)
def test_actions_are_optional(content):
    reply = parse_reply(content)
    assert (reply.trades, reply.watchlist_changes) == ([], [])


@pytest.mark.parametrize(
    "content",
    [
        None,
        "",
        "not json",
        "[]",
        "{}",
        '{"message": " "}',
        '{"message": 1}',
        '{"message": "ok", "trades": "AAPL"}',
        '{"message": "ok", "trades": [',
    ],
)
def test_unusable_reply(content):
    with pytest.raises(ValueError):
        parse_reply(content)
