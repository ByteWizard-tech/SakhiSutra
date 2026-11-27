import io
from pathlib import Path

from core.cli import run
from core.ledger import verify_chain

DEMO = Path(__file__).parent.parent / "demo/demo_order.json"


def test_demo_file_plays_end_to_end():
    out = io.StringIO()
    s = run(str(DEMO), out)
    text = out.getvalue()
    assert "Fair price ₹300 per piece" in text and "₹45,000" in text
    assert "Lakshmi, 40 cotton kurtas for you. Please deliver by the 15th." in text
    assert "Rekha is behind" in text and "Move 11 cotton kurtas to Kavya" in text
    assert "You earned ₹3,600 (40 × ₹90 labour)" in text
    assert s.get("orders", "o_1")["status"] == "paid"
    assert sum(a["pieces"] for a in s.find("assignments", order_id="o_1")) == 500
    paid = [r["payload"]["amount"] for r in s.ledger if r["event_type"] == "payout_paid"]
    assert sum(paid) == 45000 and len(paid) == 12
    assert verify_chain(s.ledger) == (True, None)
    assert "chain verified" in text


def test_demo_payout_has_majority_votes_first():
    s = run(str(DEMO), io.StringIO())
    types = [r["event_type"] for r in s.ledger]
    votes = [r for r in s.ledger if r["event_type"] == "payout_vote"]
    voters = {r["member_id"] for r in votes}
    assert "m_savitha" in voters and len(voters - {"m_savitha"}) >= 7  # leader + 7 members
    assert max(r["seq"] for r in votes) < types.index("payout_approved") + 1



def test_demo_vote_wording():
    out = io.StringIO()
    run(str(DEMO), out)
    text = out.getvalue()
    assert "Thank you. 6 of 7 members have approved; the leader's approval is also needed." in text
    assert "Thank you. All 7 member approvals in; waiting for the leader." in text
    assert "Payout approved by 8 members" in text
