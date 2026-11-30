import re
import sqlite3
from datetime import datetime

from core import config, llm, preflight, reset_demo
from core.store import SQLiteStore


def test_reset_backs_up_then_seeds(tmp_path):
    path = str(tmp_path / "d.db")
    s = SQLiteStore(path)
    s.db.execute("update members set name = 'Changed' where member_id = 'm_lakshmi'")
    s.db.close()
    backup, codes = reset_demo.reset(path, now=datetime(2026, 12, 12, 9, 0, 0))
    assert backup == path + ".bak-20261212-090000"
    old = sqlite3.connect(backup).execute("select name from members where member_id='m_lakshmi'").fetchone()
    new = sqlite3.connect(path).execute("select name from members where member_id='m_lakshmi'").fetchone()
    assert old == ("Changed",) and new == ("Lakshmi",)
    assert "5163  m_lakshmi" in codes and len(codes.splitlines()) == 12


def test_reset_fresh_path(tmp_path, capsys):
    assert reset_demo.main(["--sqlite", str(tmp_path / "new" / "d.db")]) == 0
    assert "nothing backed up" in capsys.readouterr().out


def test_preflight_never_prints_values_or_calls_sarvam(monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "SECRET-VALUE-123")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "SECRET-VALUE-123")
    monkeypatch.setattr(llm, "complete", lambda *a, **k: "OK")
    assert preflight.main() == 1  # other keys and the reference photo are unset in tests
    out = capsys.readouterr().out
    assert "SECRET-VALUE-123" not in out and "sarvam" not in re.sub(r"sarvam_[a-z_]+", "", out.lower())
    assert "PASS  Gemini answered" in out and "PASS  ledger chain verified" in out and "FAIL  reference photo" in out
    assert "SARVAM_API_KEY" in out  # listed by name as missing


def test_preflight_offline(capsys):
    assert preflight.main() == 1
    assert "FAIL  Gemini: GEMINI_API_KEY not set" in capsys.readouterr().out


def test_preflight_required_keys(monkeypatch):
    keys = preflight.env_keys()
    monkeypatch.setattr(config, "ORCHESTRATOR", "local")
    need = preflight.required(keys)
    assert {"GEMINI_API_KEY", "TELEGRAM_BOT_TOKEN", "SARVAM_API_KEY", "DASHBOARD_TOKEN", "REFERENCE_PHOTO_URL"} <= set(need)
    assert not {"GEMINI_MODELS", "STORE", "LYZR_API_KEY", "SAMPLE_PHOTO_URL"} & set(need)
    monkeypatch.setattr(config, "ORCHESTRATOR", "lyzr")
    assert "LYZR_AGENT_ID" in preflight.required(keys)
