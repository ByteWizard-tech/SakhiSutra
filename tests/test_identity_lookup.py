from core import member_lang, register_member, telegram_for_member
from core.store import MemoryStore


def test_telegram_for_member():
    s = MemoryStore()
    assert telegram_for_member("m_lakshmi", s) is None
    register_member(111, "5163", s)
    assert telegram_for_member("m_lakshmi", s) == 111
    assert telegram_for_member("m_nobody", s) is None


def test_member_lang_falls_back_to_group():
    s = MemoryStore()
    assert member_lang("m_lakshmi", s) == "kn"
    m = s.get("members", "m_lakshmi")
    m["lang"] = "hi"
    s.put("members", m)
    assert member_lang("m_lakshmi", s) == "hi"
    m["lang"] = None
    s.put("members", m)
    g = s.get("groups", "g_sakhi_01")
    g["lang"] = "en"
    s.put("groups", g)
    assert member_lang("m_lakshmi", s) == "en"  # group fallback
    assert member_lang("m_nobody", s) == "kn"   # DEFAULT_LANG
