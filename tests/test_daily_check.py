import subprocess
import sys
from datetime import date
from pathlib import Path

from core import run_daily_check
from core.store import SQLiteStore
from tests.helpers import CAP, approved_order, say


def test_silent_member_flagged():
    s = approved_order()
    for mid in CAP:
        if mid != "m_bhagya":
            say(s, mid, f"I finished {CAP[mid] * 6} kurtas", day=9)
    out = run_daily_check("g_sakhi_01", date(2026, 12, 9), s)
    assert len(out) == 1 and out[0].to_member_id == "m_savitha"
    assert "Bhagya is behind: 0 done, 0 of 10 expected by now. Move 8 cotton kurtas to Kavya" in out[0].text
    assert out[0].buttons[0].value.startswith("accept_reallocation:r_")
    assert run_daily_check("g_sakhi_01", date(2026, 12, 9), s) == []  # one open proposal per member


def test_on_track_group_quiet_and_unknown_group():
    s = approved_order()
    assert run_daily_check("g_sakhi_01", date(2026, 12, 3), s) == []  # day 0: nothing expected yet
    assert run_daily_check("g_nope", date(2026, 12, 9), s) == []


def test_cli(tmp_path):
    path = str(tmp_path / "d.db")
    s = SQLiteStore(path)
    say(s, "m_savitha", "500 cotton kurtas, delivery in 20 days")
    from tests.helpers import tap
    tap(s, "approve_quote:o_1")
    tap(s, "approve_split:o_1")
    r = subprocess.run([sys.executable, "-m", "core.daily_check", "--as-of", "2026-12-09"],
                       cwd=Path(__file__).parent.parent, capture_output=True, text=True,
                       env={"PATH": "", "STORE": "sqlite", "SQLITE_PATH": path, "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 0, r.stderr
    assert "is behind" in r.stdout and "message(s)." in r.stdout
