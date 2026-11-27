import pytest

from core.agents.price import breakdown, rescale
from tests.helpers import CAP, approved_order, say, tap
from core.store import MemoryStore


@pytest.mark.parametrize("price,labour,margin", [(300, 90, 35), (280, 76, 29), (400, 162, 63), (176, 1, 0)])
def test_rescale_proportional(price, labour, margin):
    b = breakdown(500)
    assert rescale(b, price) == (labour, margin)
    assert b["material"] + b["overhead"] + labour + margin == price


def test_price_below_costs_rejected():
    s = MemoryStore()
    say(s, "m_savitha", "500 cotton kurtas, delivery in 20 days")
    tap(s, "change_quote:o_1")
    [r] = say(s, "m_savitha", "175")
    assert "does not cover material and overheads (₹175" in r.text
    assert s.get("orders", "o_1")["quoted_price_per_piece"] == 300


def test_payout_uses_rescaled_labour():
    s = MemoryStore()
    say(s, "m_savitha", "500 cotton kurtas, delivery in 20 days")
    tap(s, "change_quote:o_1")
    say(s, "m_savitha", "280")
    tap(s, "approve_quote:o_1")
    tap(s, "approve_split:o_1")
    for mid, c in CAP.items():
        say(s, mid, f"I finished {c * 10} kurtas", day=14)
    tap(s, "approve_payout:o_1", day=15)
    paid = {r["member_id"]: r["payload"]["amount"] for r in s.ledger if r["event_type"] == "payout_paid"}
    assert paid["m_lakshmi"] == 40 * 76 and sum(paid.values()) == 500 * 76
