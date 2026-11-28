import json

import httpx

from channel.telegram import Telegram


def client(handler):
    seen = []

    def record(req):
        seen.append((req.url.path, json.loads(req.content)))
        return handler(req)

    return Telegram("123:SECRET", httpx.Client(transport=httpx.MockTransport(record))), seen


def ok(result=True):
    return lambda req: httpx.Response(200, json={"ok": True, "result": result})


def test_send_with_buttons_builds_inline_keyboard():
    tg, seen = client(ok({"message_id": 1}))
    assert tg.send(42, "Fair price", [("Approve", "approve_quote:o_1"), ("Change", "change_quote:o_1")])
    path, body = seen[0]
    assert path == "/bot123:SECRET/sendMessage"
    assert body["chat_id"] == 42 and body["text"] == "Fair price"
    assert body["reply_markup"]["inline_keyboard"] == [[{"text": "Approve", "callback_data": "approve_quote:o_1"},
                                                        {"text": "Change", "callback_data": "change_quote:o_1"}]]


def test_send_without_buttons_has_no_keyboard():
    tg, seen = client(ok())
    tg.send(42, "hi")
    assert "reply_markup" not in seen[0][1]


def test_updates_long_polls_with_offset():
    tg, seen = client(ok([]))
    assert tg.updates(7) == []
    assert seen[0][1]["offset"] == 7 and seen[0][1]["timeout"] == 30


def test_api_refusal_returns_none():
    tg, _ = client(lambda req: httpx.Response(403, json={"ok": False, "description": "Forbidden: bot was blocked"}))
    assert tg.send(42, "hi") is None


def test_network_error_returns_none_and_never_logs_token(caplog):
    def boom(req):
        raise httpx.ConnectError(f"cannot reach {req.url}", request=req)

    tg, _ = client(boom)
    assert tg.updates(None) is None
    assert "SECRET" not in caplog.text
