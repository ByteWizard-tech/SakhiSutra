import pytest
from fastapi.testclient import TestClient

from core import config
from core.api import app, get_store
from tests.helpers import AUTH, approved_order

PATHS = ["/api/groups/g_sakhi_01/orders", "/api/orders/o_1/progress", "/api/orders/o_1/flags",
         "/api/groups/g_sakhi_01/ledger"]


@pytest.fixture
def client():
    s = approved_order()
    app.dependency_overrides[get_store] = lambda: s
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("path", PATHS)
def test_401_without_or_with_wrong_token(client, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get(path, headers={"Authorization": "Basic dGVzdA=="}).status_code == 401


@pytest.mark.parametrize("path", PATHS)
def test_valid_token(client, path):
    assert client.get(path, headers=AUTH).status_code == 200


def test_fails_closed_without_configured_token(client, monkeypatch):
    monkeypatch.setattr(config, "DASHBOARD_TOKEN", "")
    assert client.get(PATHS[0], headers={"Authorization": "Bearer "}).status_code == 401
    assert client.get(PATHS[0], headers=AUTH).status_code == 401


def test_no_member_endpoint(client):
    assert client.get("/member/m_lakshmi/account", headers=AUTH).status_code == 404


def test_cors_for_dashboard_origin(client):
    r = client.options(PATHS[0], headers={"Origin": "http://localhost:8501", "Access-Control-Request-Method": "GET",
                                          "Access-Control-Request-Headers": "Authorization"})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "http://localhost:8501"
    r = client.options(PATHS[0], headers={"Origin": "http://evil.test", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers
