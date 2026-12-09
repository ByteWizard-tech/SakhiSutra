"""The 3-phone demo: Savitha, Lakshmi and Rekha act; core.script_members plays the other 9 members."""
import io

from tests.helpers import assigned, say, tap
from core.agents.common import reported
from core.script_members import PHONES, run
from core.store import MemoryStore


def _finish(s, mid, day):
    left = assigned(s, mid) - reported(s, "o_1", mid)
    return say(s, mid, f"I finished {left} kurtas", day=day) if left else []


def test_three_phone_run_reaches_payout_and_lakshmi_3600():
    s, out = MemoryStore(), io.StringIO()
    [q] = say(s, "m_savitha", "500 cotton kurtas, delivery in 14 days")  # runbook wording: same-day run still moves 11
    assert "Fair price ₹300 per piece" in q.text
    tap(s, "approve_quote:o_1")
    tap(s, "approve_split:o_1")
    assert run("progress", s, out=out) == 9
    say(s, "m_lakshmi", "I finished 24 kurtas")
    moved = say(s, "m_rekha", "I finished 5 kurtas but I am delayed, my child is sick")
    assert any("Move 11 cotton kurtas to Kavya" in m.text for m in moved)
    tap(s, "accept_reallocation:r_1")
    run("finish", s, out=out)
    for mid in PHONES:
        last = _finish(s, mid, day=12)
    assert any("Proposed payout" in m.text and m.to_member_id == "m_savitha" for m in last)
    assert run("votes", s, out=out) == 7
    assert not any(r["event_type"] == "payout_paid" for r in s.ledger_rows())  # still waits for the leader
    tap(s, "approve_payout:o_1", day=13)
    [r] = say(s, "m_lakshmi", "How much did I earn?", day=13)
    assert "You earned ₹3,600 (40 × ₹90 labour)" in r.text
    assert "waiting for the leader" in out.getvalue()


def test_no_order_yet_says_so():
    import pytest
    with pytest.raises(SystemExit, match="No order yet"):
        run("progress", MemoryStore(), out=io.StringIO())
