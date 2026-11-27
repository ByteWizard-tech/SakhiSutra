import io
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core import config
from core.cli import run
from core.ledger import verify_chain
from core.store import SQLiteStore
from tests.helpers import AUTH, say

ROOT = Path(__file__).parent.parent
DEMO = str(ROOT / "demo/demo_order.json")


def test_state_survives_new_store_object(tmp_path):
    path = str(tmp_path / "s.db")
    s1 = SQLiteStore(path)
    say(s1, "m_savitha", "500 cotton kurtas, delivery in 20 days")
    del s1
    s2 = SQLiteStore(path)
    o = s2.get("orders", "o_1")
    assert o["quoted_price_per_piece"] == 300 and o["status"] == "draft"
    assert len(s2.find("members")) == 12  # seed not loaded twice
    assert s2.ledger_rows()[0]["event_type"] == "quote_proposed"
    assert s2.next_id("o") == 2


def test_demo_identical_on_sqlite_and_memory(tmp_path):
    mem, sql = io.StringIO(), io.StringIO()
    run(DEMO, mem)
    s = run(DEMO, sql, store=SQLiteStore(str(tmp_path / "d.db")))
    assert mem.getvalue() == sql.getvalue()
    assert verify_chain(s.ledger_rows()) == (True, None)
    assert isinstance(s.get("assignments", "a_o_1_m_lakshmi")["overridden"], bool)


def test_ledger_append_only_in_sqlite(tmp_path):
    path = str(tmp_path / "l.db")
    s = SQLiteStore(path)
    say(s, "m_savitha", "500 cotton kurtas, delivery in 20 days")
    db = sqlite3.connect(path)
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("update ledger set payload = '{}' where seq = 1")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("delete from ledger")


def test_failed_event_rolls_back(tmp_path, monkeypatch):
    from core.agents import price
    s = SQLiteStore(str(tmp_path / "r.db"))

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(price, "explain", boom)  # fails after the order row is written
    say(s, "m_savitha", "500 cotton kurtas, delivery in 20 days")
    assert s.find("orders") == [] and s.ledger_rows() == []


def test_cli_process_and_api_share_the_file(tmp_path, monkeypatch):
    path = str(tmp_path / "shared.db")
    r = subprocess.run([sys.executable, "-m", "core.cli", DEMO, "--sqlite", path], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    from core import api, orchestrator
    monkeypatch.setattr(config, "STORE", "sqlite")
    monkeypatch.setattr(config, "SQLITE_PATH", path)
    monkeypatch.setattr(orchestrator, "_default_store", None)
    api.app.dependency_overrides.clear()
    c = TestClient(api.app, headers=AUTH)
    [o] = c.get("/api/groups/g_sakhi_01/orders").json()
    assert o["status"] == "paid"
    led = c.get("/api/groups/g_sakhi_01/ledger").json()
    assert led["chain_verified"] and len(led["rows"]) > 60
    monkeypatch.setattr(orchestrator, "_default_store", None)


def test_cli_refuses_used_file(tmp_path):
    path = str(tmp_path / "used.db")
    run(DEMO, io.StringIO(), store=SQLiteStore(path))
    r = subprocess.run([sys.executable, "-m", "core.cli", DEMO, "--sqlite", path], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode != 0 and "already has orders" in r.stderr


def test_db_init(tmp_path):
    env = {**os.environ, "STORE": "sqlite", "SQLITE_PATH": str(tmp_path / "i.db")}
    r = subprocess.run([sys.executable, "-m", "core.db", "init"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "12 members, 0 orders" in r.stdout


@pytest.mark.skipif(not os.getenv("SUPABASE_URL"), reason="needs SUPABASE_URL + SUPABASE_SERVICE_KEY and db/schema.sql applied")
def test_supabase_store_roundtrip():
    from core.store import SupabaseStore, load_seed
    s = SupabaseStore(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    load_seed(s)
    assert s.get("members", "m_lakshmi")["capacity_per_day"] == 4
    a, b = s.next_id("test"), s.next_id("test")
    assert b == a + 1
    assert verify_chain(s.ledger_rows())[0]
