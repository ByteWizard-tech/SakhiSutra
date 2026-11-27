from tests.helpers import CAP, ev, group_approves, say, tap
from core.orchestrator import handle_event
from core.store import MemoryStore


def _order_and_pay(s, oid, text, day0):
    say(s, "m_savitha", text, day=day0)
    tap(s, f"approve_quote:{oid}", day=day0)
    tap(s, f"approve_split:{oid}", day=day0)
    for mid in CAP:
        a = s.get("assignments", f"a_{oid}_{mid}")
        say(s, mid, f"I finished {a['pieces']} pieces", day=day0 + 2)
    group_approves(s, oid, day0 + 3)


def test_all_time_total_across_orders():
    s = MemoryStore()
    _order_and_pay(s, "o_1", "500 cotton kurtas, delivery in 20 days", 1)
    _order_and_pay(s, "o_2", "100 cotton bags, delivery in 20 days", 5)
    [r] = say(s, "m_lakshmi", "How much have I earned?", day=10)
    lak = [x["payload"]["amount"] for x in s.ledger if x["event_type"] == "payout_paid" and x["member_id"] == "m_lakshmi"]
    assert len(lak) == 2
    assert f"All orders so far: ₹{sum(lak):,} from 2 orders." in r.text
    assert "You earned ₹720 (8 × ₹90 labour)" in r.text  # latest order: 100 bags -> 8 for Lakshmi


def test_no_total_before_any_payout():
    s = MemoryStore()
    say(s, "m_savitha", "500 cotton kurtas, delivery in 20 days")
    tap(s, "approve_quote:o_1")
    tap(s, "approve_split:o_1")
    [r] = say(s, "m_lakshmi", "How much have I earned?")
    assert "All orders" not in r.text
