from core.ledger import verify_chain
from core.orchestrator import handle_event
from tests.helpers import CAP, NAME, approved_order, assigned, ev, group_approves, say, tap


def _finish_everyone(s, day=14, skip=()):
    out = []
    for mid in CAP:
        if mid in skip:
            continue
        left = assigned(s, mid) - sum(p["pieces"] for p in s.find("progress", order_id="o_1", member_id=mid))
        if left:
            out += say(s, mid, f"I finished {left} kurtas", day)
    return out


def _delay_arc(s):
    for mid in CAP:
        if mid != "m_rekha":
            say(s, mid, f"I finished {CAP[mid] * 6} kurtas", day=9)
    return say(s, "m_rekha", "I finished 5 kurtas but I am delayed, my child is sick", day=9)


def test_track_proposes_and_reallocates():
    s = approved_order()
    out = _delay_arc(s)
    prop = next(m for m in out if m.to_member_id == "m_savitha")
    assert "Rekha is behind" in prop.text and "Move 11 cotton kurtas to Kavya" in prop.text
    assert prop.buttons[0].value == "accept_reallocation:r_1"
    tap(s, "accept_reallocation:r_1", day=9)
    assert assigned(s, "m_rekha") == 29 and assigned(s, "m_kavya") == 71
    assert sum(a["pieces"] for a in s.find("assignments", order_id="o_1")) == 500
    [again] = tap(s, "accept_reallocation:r_1", day=9)
    assert again.text == "Already decided."


def test_on_track_member_not_flagged():
    s = approved_order()
    out = say(s, "m_lakshmi", "I finished 24 kurtas", day=9)
    assert [m.to_member_id for m in out] == ["m_lakshmi"]


def test_progress_clamped():
    s = approved_order()
    [r] = say(s, "m_lakshmi", "I finished 55 kurtas", day=14)
    assert "counted 40" in r.text and "40 of 40" in r.text


def test_full_demo_arc():
    s = approved_order()
    _delay_arc(s)
    tap(s, "accept_reallocation:r_1", day=9)
    out = handle_event(ev("m_meena", "photo", photo="https://example.test/meena.jpg", day=10), s)
    flag_msg = next(m for m in out if m.to_member_id == "m_savitha")
    assert "The group decides" in flag_msg.text and "reject" not in flag_msg.text.lower().split("decides")[0]
    assert s.get("quality_flags", "f_1")["status"] == "open"  # a flag, never an automatic rejection
    out = _finish_everyone(s)
    assert not any("payout" in m.text.lower() for m in out)  # open flag blocks delivery
    out = tap(s, "approve_photo:f_1", day=14)
    proposal = next(m for m in out if "Proposed payout" in m.text)
    assert "Total ₹45,000" in proposal.text and "Lakshmi: 40 × ₹90 = ₹3,600" in proposal.text
    assert not [r for r in s.ledger if r["event_type"] == "payout_paid"]  # nothing paid before approval
    out = group_approves(s)
    paid = [r for r in s.ledger if r["event_type"] == "payout_paid"]
    assert sum(r["payload"]["amount"] for r in paid) == 45000 == 500 * 90
    types = [r["event_type"] for r in s.ledger]
    assert types.index("payout_approved") < types.index("payout_paid")
    lak = next(m for m in out if m.to_member_id == "m_lakshmi")
    assert "₹3,600" in lak.text and lak.speak
    [acct] = say(s, "m_lakshmi", "How much did I earn?", day=16)
    assert acct.text == ("Lakshmi, you submitted 40 cotton kurtas, 40 accepted. "
                         "You earned ₹3,600 (40 × ₹90 labour), approved on 15 Dec. "
                         "All orders so far: ₹3,600 from 1 order.")
    assert not any(n in acct.text for mid, n in NAME.items() if mid != "m_lakshmi")
    assert s.get("orders", "o_1")["status"] == "paid"
    assert s.get("orders", "o_1")["delivered_at"] == "2026-12-14"
    assert verify_chain(s.ledger) == (True, None)
    [twice] = tap(s, "approve_payout:o_1", day=15)
    assert twice.text == "Already approved."
    assert len([r for r in s.ledger if r["event_type"] == "payout_paid"]) == 12


def test_payout_needs_delivery_and_leader():
    s = approved_order()
    [r] = tap(s, "approve_payout:o_1")
    assert r.text == "The order is not delivered yet."
    _finish_everyone(s)
    from core import config
    config_rule, config.APPROVAL_RULE = config.APPROVAL_RULE, "leader"
    try:
        [r] = tap(s, "approve_payout:o_1", member="m_lakshmi")
        assert r.text == "Only the leader can do this."
        assert not [x for x in s.ledger if x["event_type"] == "payout_paid"]
        out = tap(s, "approve_payout:o_1")  # leader rule still works: leader alone pays
        assert len([x for x in s.ledger if x["event_type"] == "payout_paid"]) == 12
    finally:
        config.APPROVAL_RULE = config_rule


def test_rejected_flag_reduces_pay():
    s = approved_order()
    say(s, "m_meena", "I finished 10 kurtas", day=6)
    handle_event(ev("m_meena", "photo", photo="https://example.test/m.jpg", day=6), s)
    tap(s, "reject_flag:f_1", day=6)
    _finish_everyone(s)
    group_approves(s)
    meena = next(r for r in s.ledger if r["event_type"] == "payout_paid" and r["member_id"] == "m_meena")
    assert meena["payload"] == {"amount": 30 * 90, "accepted": 30, "rate": 90}


def test_change_payout_override():
    s = approved_order()
    _finish_everyone(s)
    tap(s, "change_payout:o_1", day=15)
    out = say(s, "m_savitha", "Lakshmi 3500", day=15)
    assert "₹3,500 (set by leader)" in out[0].text
    assert any(m.to_member_id == "m_lakshmi" and "your share is ₹3,500" in m.text for m in out)
    group_approves(s)
    paid = [x for x in s.ledger if x["event_type"] == "payout_paid"]
    assert next(x for x in paid if x["member_id"] == "m_lakshmi")["payload"]["amount"] == 3500
    proposed = [x for x in s.ledger if x["event_type"] == "payout_approved"][-1]["payload"]
    assert sum(x["payload"]["amount"] for x in paid) == proposed["total"]
    assert len(proposed["approved_by"]) == 8


def test_account_before_payout_and_leader_view():
    s = approved_order()
    say(s, "m_lakshmi", "I finished 12 kurtas", day=6)
    [r] = say(s, "m_lakshmi", "How many pieces have I submitted?", day=6)
    assert "submitted 12" in r.text and "after the group approves" in r.text
    out = say(s, "m_savitha", "how much have I earned", day=6)
    assert any("Group view" in m.text and "12 of 500" in m.text for m in out)
