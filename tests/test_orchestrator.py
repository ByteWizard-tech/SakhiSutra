from core.ledger import verify_chain
from core.orchestrator import handle_event
from core.store import MemoryStore
from shared.contract import InboundEvent

TS = "2026-12-03T10:12:00+05:30"


def ev(member, kind="voice", text="", button=None):
    return InboundEvent(member_id=member, group_id="g_sakhi_01", kind=kind, text=text, lang="kn",
                        button_value=button, ts=TS)


def _quote(s):
    return handle_event(ev("m_savitha", text="500 cotton kurtas, delivery in 20 days"), s)


def test_quote_flow_to_tasks():
    s = MemoryStore()
    [q] = _quote(s)
    assert "₹300" in q.text and "₹45,000" in q.text
    assert [b.value for b in q.buttons] == ["approve_quote:o_1", "change_quote:o_1"]
    [sp] = handle_event(ev("m_savitha", "button", button="approve_quote:o_1"), s)
    assert "Lakshmi: 40" in sp.text and "12 working days" in sp.text
    out = handle_event(ev("m_savitha", "button", button="approve_split:o_1"), s)
    lak = next(m for m in out if m.to_member_id == "m_lakshmi")
    assert lak.text == "Lakshmi, 40 cotton kurtas for you. Please deliver by the 15th." and lak.speak
    assert sum(a["pieces"] for a in s.find("assignments", order_id="o_1")) == 500
    assert len([m for m in out if m.speak]) == 12
    assert verify_chain(s.ledger) == (True, None)
    assert [r["event_type"] for r in s.ledger][:4] == ["quote_proposed", "quote_approved",
                                                       "split_proposed", "split_approved"]


def test_double_tap_idempotent():
    s = MemoryStore()
    _quote(s)
    handle_event(ev("m_savitha", "button", button="approve_quote:o_1"), s)
    [again] = handle_event(ev("m_savitha", "button", button="approve_quote:o_1"), s)
    assert again.text == "Already approved."


def test_member_cannot_approve_or_order():
    s = MemoryStore()
    _quote(s)
    [r] = handle_event(ev("m_lakshmi", "button", button="approve_quote:o_1"), s)
    assert r.text == "Only the leader can do this."
    assert s.get("orders", "o_1")["status"] == "draft"
    [r] = handle_event(ev("m_lakshmi", text="100 bags in 10 days"), s)
    assert "Only the leader" in r.text


def test_unknown_member():
    [r] = handle_event(ev("m_stranger", text="hi"), MemoryStore())
    assert "not registered" in r.text


def test_missing_fields_asks():
    from core.agents import price
    from core.agents.common import Ctx
    s = MemoryStore()
    [r] = price.handle(Ctx(s, ev("m_savitha"), s.get("members", "m_savitha")), "new_order", None, {"product": "kurtas"})
    assert r.text == "How many pieces, and in how many days?"
    assert s.find("orders") == []


def test_change_quote():
    s = MemoryStore()
    _quote(s)
    handle_event(ev("m_savitha", "button", button="change_quote:o_1"), s)
    [r] = handle_event(ev("m_savitha", text="280"), s)
    assert "₹280" in r.text and "₹20 below" in r.text
    assert "Labour becomes ₹76 per piece and group margin ₹29" in r.text
    o = s.get("orders", "o_1")
    assert (o["quoted_price_per_piece"], o["labour_per_piece"], o["margin_per_piece"]) == (280, 76, 29)


def test_change_split_override():
    s = MemoryStore()
    _quote(s)
    handle_event(ev("m_savitha", "button", button="approve_quote:o_1"), s)
    handle_event(ev("m_savitha", "button", button="change_split:o_1"), s)
    [r] = handle_event(ev("m_savitha", text="Lakshmi 30"), s)
    assert "Lakshmi: 30 (set by leader)" in r.text
    a = s.get("assignments", "a_o_1_m_lakshmi")
    assert a["pieces"] == 30 and a["overridden"]
    assert sum(x["pieces"] for x in s.find("assignments", order_id="o_1")) == 500


def test_split_before_quote_rejected():
    s = MemoryStore()
    _quote(s)
    [r] = handle_event(ev("m_savitha", "button", button="approve_split:o_1"), s)
    assert r.text == "Please approve the quote first."
