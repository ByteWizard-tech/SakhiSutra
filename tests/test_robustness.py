import logging
import threading

from core import llm, orchestrator
from core.agents import price
from core.ledger import verify_chain
from core.orchestrator import SORRY, handle_event
from tests.helpers import approved_order, ev


def test_exception_becomes_friendly_reply(monkeypatch, caplog):
    s = approved_order()
    monkeypatch.setattr(price, "breakdown", lambda *a, **k: 1 / 0)
    with caplog.at_level(logging.ERROR, logger="sakhisutra.core"):
        out = handle_event(ev("m_savitha", text="100 bags in 10 days"), s)
    assert out[0].to_member_id == "m_savitha" and out[0].text == SORRY
    assert "ZeroDivisionError" in caplog.text and "member=m_savitha" in caplog.text


def test_member_error_notifies_leader(monkeypatch):
    s = approved_order()
    monkeypatch.setattr("core.agents.track.reported", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    out = handle_event(ev("m_lakshmi", text="I finished 5 kurtas", day=5), s)
    assert [m.to_member_id for m in out] == ["m_lakshmi", "m_savitha"]
    assert out[0].text == SORRY and "RuntimeError" in out[1].text


def test_20_threads_unique_ids_valid_chain():
    s = approved_order()
    members = [m["member_id"] for m in s.find("members")]
    errors = []

    def worker(i):
        try:
            handle_event(ev(members[i % len(members)], text="I finished 1 kurtas", day=5), s)
        except Exception as e:  # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    ids = [p["progress_id"] for p in s.find("progress")]
    assert len(ids) == 20 and len(set(ids)) == 20
    assert verify_chain(s.ledger) == (True, None)
    assert [r["seq"] for r in s.ledger] == list(range(1, len(s.ledger) + 1))


def test_ids_from_counter_not_count():
    s = approved_order()
    s.tables["orders"].clear()  # a count-based id would reuse o_1
    handle_event(ev("m_savitha", text="100 bags in 10 days"), s)
    assert [o["order_id"] for o in s.find("orders")] == ["o_2"]


def test_gemini_failure_is_logged(monkeypatch, caplog):
    monkeypatch.setattr(llm.config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr(llm, "_client", lambda: (_ for _ in ()).throw(TimeoutError("10s")))
    with caplog.at_level(logging.WARNING, logger="sakhisutra.llm"):
        assert llm.complete("hi") is None
    assert "TimeoutError" in caplog.text


def test_gemini_client_has_10s_timeout(monkeypatch):
    monkeypatch.setattr(llm.config, "GEMINI_API_KEY", "fake")
    assert llm._client()._api_client._http_options.timeout == 10_000
