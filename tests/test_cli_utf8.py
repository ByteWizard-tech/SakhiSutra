"""Simulates a Windows console: stdout that cannot encode ₹ or →. Every CLI must still print."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


def _run(args, tmp_path):
    env = {**os.environ, "PYTHONIOENCODING": "ascii", "STORE": "sqlite", "SQLITE_PATH": str(tmp_path / "u.db"),
           "GEMINI_API_KEY": ""}
    return subprocess.run([sys.executable, "-m", *args], cwd=ROOT, env=env, capture_output=True)


@pytest.mark.parametrize("args,expect", [
    (["core.cli", "demo/demo_order.json"], "₹3,600"),
    (["core.seed", "--codes"], "m_lakshmi"),
    (["core.db", "init"], "12 members"),
    (["core.daily_check", "--as-of", "2026-12-09"], "message(s)."),
    (["core.llm_check"], "GEMINI_API_KEY is not set"),
])
def test_cli_prints_utf8_on_ascii_console(args, expect, tmp_path):
    r = _run(args, tmp_path)
    out = r.stdout.decode("utf-8")
    assert "UnicodeEncodeError" not in r.stderr.decode("utf-8", "replace")
    assert expect in out
    assert r.returncode in (0, 1)  # llm_check exits 1 without a key, by design


def test_tzdata_installed_and_ist_resolves():
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    import tzdata  # noqa: F401  (required on Windows, which has no system tz database)
    assert datetime(2026, 12, 3, tzinfo=ZoneInfo("Asia/Kolkata")).utcoffset() == timedelta(hours=5, minutes=30)
