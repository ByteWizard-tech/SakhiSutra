from pathlib import Path

from core import seed
from core.store import MemoryStore


def test_seed_group():
    s = MemoryStore()
    members = s.find("members", group_id="g_sakhi_01")
    assert len(members) == 12
    assert sum(m["capacity_per_day"] for m in members) == 50
    assert s.get("members", "m_lakshmi")["capacity_per_day"] == 4
    assert [m["member_id"] for m in s.find("members", role="leader")] == ["m_savitha"]


def test_get_returns_copy():
    s = MemoryStore()
    s.get("members", "m_lakshmi")["name"] = "X"
    assert s.get("members", "m_lakshmi")["name"] == "Lakshmi"


def test_seed_sql_in_sync():
    assert (Path(__file__).parent.parent / "db/seed.sql").read_text() == seed.to_sql()
