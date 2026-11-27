from core.agents.pay import needed
from tests.helpers import CAP, VOTERS, approved_order, say, tap


def _delivered():
    s = approved_order()
    out = []
    for mid, c in CAP.items():
        out = say(s, mid, f"I finished {c * 10} kurtas", day=14)
    return s, out


def paid(s):
    return [r for r in s.ledger if r["event_type"] == "payout_paid"]


def test_needed_is_more_than_half():
    assert needed(12) == 7 and needed(11) == 6 and needed(1) == 1


def test_each_member_gets_her_own_line():
    s, out = _delivered()
    lak = next(m for m in out if m.to_member_id == "m_lakshmi")
    assert lak.text.startswith("Lakshmi, your share is ₹3,600 (40 × ₹90)")
    assert [b.value for b in lak.buttons] == ["approve_payout:o_1", "query_payout:o_1"]
    assert "Kavya" not in lak.text
    leader = next(m for m in out if m.to_member_id == "m_savitha")
    assert "Needs the leader's approval plus 7 member approvals (more than half of the 12)." in leader.text


def test_leader_alone_not_enough_and_members_alone_not_enough():
    s, _ = _delivered()
    [r] = tap(s, "approve_payout:o_1", day=15)
    assert r.text == "Thank you. 0 of 7 members have approved; the leader has approved." and not paid(s)
    s, _ = _delivered()
    [r] = tap(s, "approve_payout:o_1", day=15, member="m_lakshmi")
    assert r.text == "Thank you. 1 of 7 members have approved; the leader's approval is also needed."
    for mid in VOTERS[1:] + ["m_kavya", "m_rekha"]:  # 9 members, no leader
        [r] = tap(s, "approve_payout:o_1", day=15, member=mid)
    assert r.text == "Thank you. All 7 member approvals in; waiting for the leader." and not paid(s)
    tap(s, "approve_payout:o_1", day=15)
    assert len(paid(s)) == 12


def test_leader_plus_six_members_not_enough():
    s, _ = _delivered()
    for mid in VOTERS[:6]:
        tap(s, "approve_payout:o_1", day=15, member=mid)
    [r] = tap(s, "approve_payout:o_1", day=15)  # leader + 6 members = 7 approvals: not enough
    assert r.text == "Thank you. 6 of 7 members have approved; the leader has approved." and not paid(s)


def test_leader_plus_seven_members_pays_and_votes_logged():
    s, _ = _delivered()
    for mid in VOTERS[:6]:
        tap(s, "approve_payout:o_1", day=15, member=mid)
    [r] = tap(s, "approve_payout:o_1", day=15, member=VOTERS[6])
    assert r.text == "Thank you. All 7 member approvals in; waiting for the leader." and not paid(s)
    tap(s, "approve_payout:o_1", day=15)  # leader: 8 approvals
    assert len(paid(s)) == 12
    votes = [r for r in s.ledger if r["event_type"] == "payout_vote"]
    assert len(votes) == 8 and {r["member_id"] for r in votes} == set(VOTERS) | {"m_savitha"}
    types = [r["event_type"] for r in s.ledger]
    assert types.index("payout_approved") > max(i for i, t in enumerate(types) if t == "payout_vote")


def test_double_vote_counts_once():
    s, _ = _delivered()
    tap(s, "approve_payout:o_1", day=15, member="m_lakshmi")
    [r] = tap(s, "approve_payout:o_1", day=15, member="m_lakshmi")
    assert r.text == "You have already approved this payout."


def test_query_pauses_until_leader_resumes():
    s, _ = _delivered()
    out = tap(s, "query_payout:o_1", day=15, member="m_rekha")
    assert "paused" in out[0].text and out[1].to_member_id == "m_savitha" and "Rekha has a question" in out[1].text
    assert any(r["event_type"] == "payout_query" for r in s.ledger)
    for mid in VOTERS:
        [r] = tap(s, "approve_payout:o_1", day=15, member=mid)
    assert "paused" in r.text and not paid(s)
    tap(s, "approve_payout:o_1", day=15)  # leader approval resumes and completes
    assert len(paid(s)) == 12


def test_change_resets_votes():
    s, _ = _delivered()
    for mid in VOTERS:
        tap(s, "approve_payout:o_1", day=15, member=mid)
    tap(s, "change_payout:o_1", day=15)
    say(s, "m_savitha", "Lakshmi 3500", day=15)
    [r] = tap(s, "approve_payout:o_1", day=15)  # old votes no longer count
    assert r.text == "Thank you. 0 of 7 members have approved; the leader has approved." and not paid(s)
