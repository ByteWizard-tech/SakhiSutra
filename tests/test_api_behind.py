from fastapi.testclient import TestClient

from tests.helpers import AUTH

from core.api import app, get_store
from tests.helpers import approved_order, say


def _rows(s, q=""):
    app.dependency_overrides[get_store] = lambda: s
    try:
        return {r["member_id"]: r for r in TestClient(app, headers=AUTH).get(f"/api/orders/o_1/progress{q}").json()}
    finally:
        app.dependency_overrides.clear()


def test_behind_uses_as_of_and_order_dates():
    s = approved_order()
    say(s, "m_lakshmi", "I finished 24 kurtas", day=9)
    say(s, "m_rekha", "I finished 5 kurtas", day=9)
    r = _rows(s, "?as_of=2026-12-09")
    assert r["m_rekha"]["expected"] == 20 and r["m_rekha"]["behind"] is True
    assert r["m_lakshmi"]["behind"] is False
    early = _rows(s, "?as_of=2026-11-01")  # before the order: clamped to start, nothing expected
    assert early["m_rekha"]["as_of"] == "2026-12-03" and not any(x["behind"] for x in early.values())
    late = _rows(s, "?as_of=2027-01-31")    # after due: clamped to due, everything expected
    assert late["m_lakshmi"]["as_of"] == "2026-12-15" and late["m_lakshmi"]["expected"] == 40


def test_bad_as_of_rejected():
    s = approved_order()
    app.dependency_overrides[get_store] = lambda: s
    try:
        assert TestClient(app, headers=AUTH).get("/api/orders/o_1/progress?as_of=yesterday").status_code == 422
    finally:
        app.dependency_overrides.clear()
