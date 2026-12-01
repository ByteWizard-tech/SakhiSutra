import json

import httpx
import pytest

from core import config, lyzr, orchestrator
from tests.helpers import approved_order, say


@pytest.fixture
def keyed(monkeypatch):
    monkeypatch.setattr(config, "LYZR_API_KEY", "test-key")
    monkeypatch.setattr(config, "LYZR_AGENT_ID", "agent-1")
    monkeypatch.setattr(config, "LYZR_API_URL", "https://lyzr.invalid/v3/inference/chat/")


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_request_shape_and_parse(keyed):
    seen = {}

    def h(req):
        seen["key"], seen["body"] = req.headers["x-api-key"], json.loads(req.content)
        return httpx.Response(200, json={"response": '{"intent": "new_order", "fields": {"quantity": 500, "deadline_days": 20}}'})
    assert lyzr.parse("500 kurtas in 20 days", client=client(h)) == \
        {"intent": "new_order", "fields": {"quantity": 500, "deadline_days": 20}}
    assert seen["key"] == "test-key" and seen["body"]["agent_id"] == "agent-1" and "500 kurtas" in seen["body"]["message"]


@pytest.mark.parametrize("handler", [
    lambda r: httpx.Response(500, json={}),
    lambda r: httpx.Response(200, json={"response": "not json"}),
    lambda r: httpx.Response(200, json={"response": '{"intent": "new_order", "fields": {"quantity": -5}}'}),
    lambda r: httpx.Response(200, text="<html>"),
    lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("slow")),
])
def test_failures_return_none(keyed, handler):
    assert lyzr.parse("x", client=client(handler)) is None


def test_no_key_no_call(monkeypatch):
    monkeypatch.setattr(config, "LYZR_API_KEY", "")
    assert lyzr.parse("x", client=client(lambda r: pytest.fail("called"))) is None


def test_orchestrator_uses_lyzr_intent_but_python_maths(keyed, monkeypatch):
    monkeypatch.setattr(lyzr, "chat", lambda *a, **k: '{"intent": "progress_update", "fields": {"count": 10}}')
    o = orchestrator.LyzrOrchestrator()
    assert o.understand("anything") == {"intent": "progress_update", "fields": {"pieces": 10}, "source": "lyzr"}
    s = approved_order()
    monkeypatch.setattr(orchestrator, "_orchestrator", o)
    [r] = say(s, "m_lakshmi", "naanu hattu mugiside", day=6)
    assert "10 of 40" in r.text


def test_lyzr_check_offline(capsys, monkeypatch):
    from core import lyzr_check
    monkeypatch.setattr(config, "LYZR_API_KEY", "")
    assert lyzr_check.main([]) == 1 and "LYZR_API_KEY" in capsys.readouterr().out


def test_lyzr_check_counts(keyed, capsys, monkeypatch):
    from core import lyzr_check
    monkeypatch.setattr(lyzr, "parse", lambda t: {"intent": "account_query", "fields": {}} if "?" in t else None)
    assert lyzr_check.main(["--pace", "0"]) == 1
    assert "parsed by Lyzr" in capsys.readouterr().out
