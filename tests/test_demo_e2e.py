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
