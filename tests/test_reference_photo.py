from core import llm
from core.orchestrator import handle_event
from tests.helpers import approved_order, ev, say


def photo(s, member, url, caption="", day=6):
    return handle_event(ev(member, "photo", text=caption, photo=url, day=day), s)


def test_leader_sets_reference_with_caption():
    s = approved_order()
    [r] = photo(s, "m_savitha", "https://example.test/ref.jpg", "Reference piece")
    assert "reference piece" in r.text
    assert s.get("groups", "g_sakhi_01")["reference_photo_url"] == "https://example.test/ref.jpg"
    assert s.ledger[-1]["event_type"] == "reference_set"


def test_member_caption_reference_is_just_a_sample():
    s = approved_order()
    photo(s, "m_lakshmi", "https://example.test/x.jpg", "reference")
    assert s.get("groups", "g_sakhi_01")["reference_photo_url"] is None


def test_vision_runs_with_reference(monkeypatch):
    s = approved_order()
    photo(s, "m_savitha", "https://example.test/ref.jpg", "reference")
    calls = []
    monkeypatch.setattr(llm, "judge_photo", lambda sample, ref: calls.append((sample, ref)) or (False, "Hem is uneven."))
    say(s, "m_meena", "I finished 10 kurtas", day=6)
    out = photo(s, "m_meena", "https://example.test/meena.jpg")
    assert calls == [("https://example.test/meena.jpg", "https://example.test/ref.jpg")]
    leader = next(m for m in out if m.to_member_id == "m_savitha")
    assert "Hem is uneven." in leader.text and leader.buttons[0].value == "accept_flag:f_1"
    assert s.get("quality_flags", "f_1")["status"] == "open"  # flag, never a rejection
    monkeypatch.setattr(llm, "judge_photo", lambda sample, ref: (True, "Matches."))
    [ok] = photo(s, "m_lakshmi", "https://example.test/l.jpg")
    assert "matches the reference" in ok.text


def test_reference_from_config(monkeypatch):
    import importlib
    from core import config, seed
    monkeypatch.setattr(config, "REFERENCE_PHOTO_URL", "https://example.test/cfg.jpg")
    importlib.reload(seed)
    try:
        assert seed.GROUP["reference_photo_url"] == "https://example.test/cfg.jpg"
    finally:
        monkeypatch.undo()
        importlib.reload(seed)
