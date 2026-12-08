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


def test_new_session_id_per_message(keyed):
    ids = []

    def h(req):
        ids.append(json.loads(req.content)["session_id"])
        return httpx.Response(200, json={"response": "{}"})
    c = client(h)
    lyzr.parse("a", client=c), lyzr.parse("b", client=c)
    assert len(set(ids)) == 2 and all(i.startswith("agent-1-") for i in ids)


NULLS = {"quantity": None, "deadline_days": None, "product": None, "pieces": None, "delayed": None}


def reply(intent, **fields):
    # v3 shape: the structured output is a JSON string in "response" (live run, 1 Dec 2026, parsed this way)
    return lambda r: httpx.Response(200, json={"response": json.dumps({"intent": intent, "fields": {**NULLS, **fields}}),
                                               "module_outputs": {}, "role": "assistant"})


def test_all_null_shape_account_query(keyed):
    assert lyzr.parse("How much?", client=client(reply("account_query"))) == {"intent": "account_query", "fields": {}}


def test_normal_new_order(keyed):
    got = lyzr.parse("500 cotton kurtas in 20 days",
                     client=client(reply("new_order", quantity=500, deadline_days=20, product="cotton kurtas")))
    assert got == {"intent": "new_order", "fields": {"quantity": 500, "deadline_days": 20, "product": "cotton kurtas"}}


def test_broken_playground_product_is_dropped_rest_kept(keyed):
    broken = 'kurtas\'}}```json.in.json{"intent"...'
    got = lyzr.parse("500 kurtas in 20 days",
                     client=client(reply("new_order", quantity=500, deadline_days=20, product=broken)))
    assert got == {"intent": "new_order", "fields": {"quantity": 500, "deadline_days": 20}}


@pytest.mark.parametrize("bad", [{"quantity": "500"}, {"quantity": 500.0}, {"quantity": 0}, {"quantity": 100001},
                                 {"deadline_days": 366}, {"quantity": True}])
def test_out_of_range_numbers_discard_reply(keyed, bad):
    fields = {"quantity": 500, "deadline_days": 20, **bad}
    assert lyzr.parse("x", client=client(reply("new_order", **fields))) is None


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
