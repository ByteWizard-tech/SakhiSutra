import subprocess
import sys

from core import member_for_telegram, register_member
from core.store import MemoryStore


def test_register_success_and_lookup():
    s = MemoryStore()
    m = register_member(111, "5163", s)
    assert m.to_member_id == "m_lakshmi" and "Welcome Lakshmi" in m.text
    assert member_for_telegram(111, s) == ("m_lakshmi", "g_sakhi_01")
    assert member_for_telegram(999, s) is None


def test_wrong_code():
    s = MemoryStore()
    m = register_member(111, "0000", s)
    assert m.to_member_id == "tg:111" and "not right" in m.text
    assert member_for_telegram(111, s) is None


def test_code_used_by_another_phone():
    s = MemoryStore()
    register_member(111, "5163", s)
    m = register_member(222, "5163", s)
    assert m.to_member_id == "tg:222" and "already used" in m.text
    assert member_for_telegram(111, s) == ("m_lakshmi", "g_sakhi_01")


def test_re_registration():
    s = MemoryStore()
    register_member(111, "5163", s)
    again = register_member(111, " 5163 ", s)
    assert again.to_member_id == "m_lakshmi" and "already registered" in again.text
    other = register_member(111, "2748", s)  # Meena's code from Lakshmi's phone
    assert other.to_member_id == "tg:111" and "already registered as Lakshmi" in other.text
    assert s.get("members", "m_meena")["telegram_user_id"] is None


def test_codes_unique_and_printable():
    from core.seed import MEMBERS
    assert len({m["join_code"] for m in MEMBERS}) == 12
    out = subprocess.run([sys.executable, "-m", "core.seed", "--codes"], capture_output=True, text=True).stdout
    assert "5163  m_lakshmi" in out and len(out.strip().splitlines()) == 12
