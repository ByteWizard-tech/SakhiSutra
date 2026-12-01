"""Spoken numbers need Yes before anything is stored; typed numbers do not."""
from core.orchestrator import handle_event
from tests.helpers import approved_order, ev, say


def voice(s, member, text, day=6, hour=10):
    e = ev(member, kind="voice", text=text, day=day)
    return handle_event(e.model_copy(update={"ts": e.ts.replace(hour=hour)}), s)


def tap(s, member, value, day=6, hour=10, minute=5):
    e = ev(member, kind="button", button=value, day=day)
    return handle_event(e.model_copy(update={"ts": e.ts.replace(hour=hour, minute=minute)}), s)


def progress_rows(s):
    return [r for r in s.ledger if r["event_type"] == "progress_reported"] if s.ledger else []


def done(s, mid="m_lakshmi"):
    return sum(p["pieces"] for p in s.find("progress", member_id=mid))


def test_voice_progress_needs_yes():
    s = approved_order()
    n = len(s.ledger)
    [q] = voice(s, "m_lakshmi", "I finished 10 kurtas")
    assert q.text == "You said 10 cotton kurtas finished, right?" and q.speak
    assert [b.value for b in q.buttons] == ["confirm_voice:vp_1", "reject_voice:vp_1"]
    assert done(s) == 0 and len(s.ledger) == n  # nothing stored or ledgered yet
    out = tap(s, "m_lakshmi", "confirm_voice:vp_1")
    assert "You have done 10 of 40" in out[0].text and done(s) == 10
    [p] = s.find("progress", member_id="m_lakshmi")
    assert p["ts"].startswith("2026-12-06T10:00") and p["source"] == "voice"  # original event's ts and kind
    assert len(s.ledger) > n
    assert tap(s, "m_lakshmi", "confirm_voice:vp_1")[0].text == "Already answered."
    assert done(s) == 10


def test_no_stores_nothing():
    s = approved_order()
    n = len(s.ledger)
    voice(s, "m_lakshmi", "I finished 10 kurtas")
    [r] = tap(s, "m_lakshmi", "reject_voice:vp_1")
    assert r.text == "Please say or type the number again." and r.speak
    assert done(s) == 0 and len(s.ledger) == n
    assert s.get("voice_pending", "vp_1")["status"] == "rejected"


def test_expiry():
    s = approved_order()
    voice(s, "m_lakshmi", "I finished 10 kurtas", hour=10)
    [r] = tap(s, "m_lakshmi", "confirm_voice:vp_1", hour=11, minute=0)  # 60 min > 30 min default
    assert "too long ago" in r.text and done(s) == 0
    assert s.get("voice_pending", "vp_1")["status"] == "expired"


def test_new_voice_replaces_pending():
    s = approved_order()
    voice(s, "m_lakshmi", "I finished 10 kurtas")
    [q] = voice(s, "m_lakshmi", "I finished 12 kurtas")
    assert "12 cotton kurtas" in q.text and q.buttons[0].value == "confirm_voice:vp_2"
    assert tap(s, "m_lakshmi", "confirm_voice:vp_1")[0].text == "Please say or type the number again."
    tap(s, "m_lakshmi", "confirm_voice:vp_2")
    assert done(s) == 12


def test_only_owner_can_answer():
    s = approved_order()
    voice(s, "m_lakshmi", "I finished 10 kurtas")
    assert tap(s, "m_meena", "confirm_voice:vp_1")[0].text == "That item was not found."
    assert tap(s, "m_savitha", "confirm_voice:vp_1")[0].text == "That item was not found."
    assert done(s) == 0


def test_text_unchanged():
    s = approved_order()
    [r] = say(s, "m_lakshmi", "I finished 10 kurtas", day=6)
    assert "You have done 10 of 40" in r.text and done(s) == 10


def test_voice_without_number_is_not_confirmed():
    s = approved_order()
    out = voice(s, "m_lakshmi", "How much have I earned?")
    assert not any(b.value.startswith("confirm_voice") for m in out for b in m.buttons)


def test_voice_new_order_confirmed_then_quoted():
    from core.store import MemoryStore
    s = MemoryStore()
    [q] = voice(s, "m_savitha", "500 cotton kurtas, delivery in 20 days", day=3)
    assert q.text == "You said a new order of 500 cotton kurtas in 20 days, right?"
    assert s.find("orders") == [] and s.ledger == []
    [quote] = tap(s, "m_savitha", "confirm_voice:vp_1", day=3)
    assert "Fair price ₹300 per piece" in quote.text and quote.speak
    assert s.get("orders", "o_1")["created_at"].startswith("2026-12-03T10:00")


def test_sqlite_round_trip(tmp_path):
    from core.store import SQLiteStore
    s = SQLiteStore(str(tmp_path / "v.db"))
    voice(s, "m_savitha", "500 cotton kurtas, delivery in 20 days", day=3)
    p = s.get("voice_pending", "vp_1")
    assert p["fields"]["quantity"] == 500 and p["event"]["kind"] == "voice" and p["status"] == "open"
    assert "Fair price ₹300" in tap(s, "m_savitha", "confirm_voice:vp_1", day=3)[0].text
