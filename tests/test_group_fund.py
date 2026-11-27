import io
from pathlib import Path

from fastapi.testclient import TestClient

from tests.helpers import AUTH

from core.api import app, get_store
from core.cli import run

DEMO = str(Path(__file__).parent.parent / "demo/demo_order.json")


def test_group_fund_and_overhead_in_ledger_view_and_api():
    out = io.StringIO()
    s = run(DEMO, out)
    rows = {r["event_type"]: r for r in s.ledger}
    assert rows["group_fund"]["payload"]["amount"] == 17500 == 35 * 500
    assert rows["overhead_reserved"]["payload"]["amount"] == 7500 == 15 * 500
    types = [r["event_type"] for r in s.ledger]
    assert types.index("payout_approved") < types.index("group_fund")
    assert "Group fund ₹17,500 (500 × ₹35 margin); overhead reserved ₹7,500" in out.getvalue()
    from tests.helpers import say
    view = say(s, "m_savitha", "how much have I earned", day=20)
    assert any("Group fund ₹17,500, overhead reserved ₹7,500." in m.text for m in view)
    app.dependency_overrides[get_store] = lambda: s
    try:
        [o] = TestClient(app, headers=AUTH).get("/api/groups/g_sakhi_01/orders").json()
    finally:
        app.dependency_overrides.clear()
    assert o["group_fund"] == 17500 and o["overhead_reserved"] == 7500
