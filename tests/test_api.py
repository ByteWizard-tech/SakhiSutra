from fastapi.testclient import TestClient

from tests.helpers import AUTH

from core.api import app, get_store
from tests.helpers import approved_order, say


def _client(s):
    app.dependency_overrides[get_store] = lambda: s
    return TestClient(app, headers=AUTH)


def test_endpoints_and_tamper():
    s = approved_order()
    say(s, "m_lakshmi", "I finished 12 kurtas", day=6)
    c = _client(s)
    [o] = c.get("/api/groups/g_sakhi_01/orders").json()
    assert o["order_id"] == "o_1" and o["status"] == "in_production"
    prog = {r["member_id"]: r for r in c.get("/api/orders/o_1/progress").json()}
    assert prog["m_lakshmi"]["reported"] == 12 and sum(r["assigned"] for r in prog.values()) == 500
    assert c.get("/api/orders/o_1/flags").json() == []
    assert c.get("/api/orders/o_404/progress").status_code == 404
    led = c.get("/api/groups/g_sakhi_01/ledger").json()
    assert led["chain_verified"] is True and led["rows"]
    s.ledger[2]["payload"]["shares"]["m_lakshmi"] = 400
    led = c.get("/api/groups/g_sakhi_01/ledger").json()
    assert led["chain_verified"] is False and led["first_bad_seq"] == 3


def test_read_only():
    c = _client(approved_order())
    assert c.post("/api/groups/g_sakhi_01/ledger").status_code == 405
    app.dependency_overrides.clear()
