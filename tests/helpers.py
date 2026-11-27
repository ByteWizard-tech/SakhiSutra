from core.orchestrator import handle_event
from core.seed import MEMBERS
from core.store import MemoryStore
from shared.contract import InboundEvent

AUTH = {"Authorization": "Bearer test-token"}  # matches tests/conftest.py
CAP = {m["member_id"]: m["capacity_per_day"] for m in MEMBERS}
NAME = {m["member_id"]: m["name"] for m in MEMBERS}


def ev(member, kind="voice", text="", button=None, day=3, photo=None):
    return InboundEvent(member_id=member, group_id="g_sakhi_01", kind=kind, text=text, lang="kn", button_value=button,
                        photo_url=photo, ts=f"2026-12-{day:02d}T10:00:00+05:30")


def say(s, member, text, day=3):
    return handle_event(ev(member, text=text, day=day), s)


def tap(s, value, day=3, member="m_savitha"):
    return handle_event(ev(member, "button", button=value, day=day), s)


def approved_order():
    s = MemoryStore()
    say(s, "m_savitha", "500 cotton kurtas, delivery in 20 days")
    tap(s, "approve_quote:o_1")
    tap(s, "approve_split:o_1")
    return s


def assigned(s, mid):
    return s.get("assignments", f"a_o_1_{mid}")["pieces"]


VOTERS = ["m_lakshmi", "m_meena", "m_roopa", "m_shanthi", "m_asha", "m_geetha", "m_pushpa"]


def group_approves(s, oid="o_1", day=15):
    """Majority rule: 7 members approve, then the leader; returns the leader's tap result (the payout)."""
    for mid in VOTERS:
        tap(s, f"approve_payout:{oid}", day, member=mid)
    return tap(s, f"approve_payout:{oid}", day)
