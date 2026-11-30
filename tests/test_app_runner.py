from fastapi.testclient import TestClient

import app as runner
from core import orchestrator as orch
from core.api import get_store
from tests.helpers import approved_order

AUTH = {"Authorization": "Bearer test-token"}


def client():
    return TestClient(runner.build_app())


def test_bot_disabled_without_token(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert runner.start_bot() is None


def test_healthz_open_and_reports_chain():
    r = client().get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["chain_verified"] is True and body["store"] == type(orch.default_store()).__name__


def test_healthz_shows_broken_chain():
    s = approved_order()
    runner.api.app.dependency_overrides[get_store] = lambda: s
    try:
        assert client().get("/healthz").json()["chain_verified"] is True
        s.ledger[2]["payload"]["shares"]["m_lakshmi"] = 400
        assert client().get("/healthz").json() == {"ok": True, "chain_verified": False, "store": "MemoryStore"}
    finally:
        runner.api.app.dependency_overrides.clear()


def test_dashboard_served_and_api_still_locked():
    c = client()
    r = c.get("/")
    assert r.status_code == 200 and "<html" in r.text.lower()
    assert c.get("/dashboard.css").status_code == 200
    assert c.get("/api/groups/g_sakhi_01/orders").status_code == 401
    assert c.get("/api/groups/g_sakhi_01/orders", headers=AUTH).status_code == 200
    assert len([r for r in runner.build_app().routes if getattr(r, "name", "") == "dashboard"]) == 1


def test_bot_crash_never_escapes():
    calls = []

    def boom():
        calls.append(1)
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env")
    runner._bot_forever(run=boom, sleep=lambda s: None, tries=3)
    assert len(calls) == 3


def test_dashboard_at_root_every_api_route_needs_token():
    """The deployed dashboard uses location.origin, so / and /api/... must be served by the same app."""
    c = client()
    r = c.get("/")
    assert r.status_code == 200 and r.text == (runner.DASHBOARD / "index.html").read_text()
    paths = [p for p in runner.build_app().openapi()["paths"] if p.startswith("/api/")]
    assert len(paths) == 4
    for p in paths:
        url = p.replace("{group_id}", "g_sakhi_01").replace("{order_id}", "o_1")
        assert c.get(url).status_code == 401, url
        assert c.get(url, headers={"Authorization": "Bearer wrong"}).status_code == 401, url
