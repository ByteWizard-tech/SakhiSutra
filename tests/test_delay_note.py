from tests.helpers import approved_order, say


def test_delay_without_number():
    s = approved_order()
    say(s, "m_rekha", "I finished 5 kurtas", day=5)
    out = say(s, "m_rekha", "I am delayed, my child is sick", day=6)
    assert out[0].to_member_id == "m_rekha" and "told your leader" in out[0].text
    leader = [m for m in out if m.to_member_id == "m_savitha"]
    assert 'Rekha reported a delay: "I am delayed, my child is sick"' in leader[0].text
    assert "Pieces unchanged: 5 of 40" in leader[0].text
    rows = s.find("progress", member_id="m_rekha")
    assert sum(r["pieces"] for r in rows) == 5
    assert rows[-1]["pieces"] == 0 and rows[-1]["note"] == "I am delayed, my child is sick"
    assert any(r["event_type"] == "delay_reported" for r in s.ledger)


def test_no_number_no_delay_asks():
    from core.agents import track
    from core.agents.common import Ctx
    from tests.helpers import ev
    s = approved_order()
    [r] = track.handle(Ctx(s, ev("m_lakshmi"), s.get("members", "m_lakshmi")), "progress_update", None, {"delayed": False})
    assert r.text == "How many pieces have you finished?"
