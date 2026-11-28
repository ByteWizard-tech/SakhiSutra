"""Run Track for every assigned member, including those who never reported.

    python -m core.daily_check                        # today, group g_sakhi_01, configured STORE
    python -m core.daily_check --as-of 2026-12-09 --group g_sakhi_01

Channel can call run_daily_check() on a timer and send the returned messages (proposals go to the leader).
"""
import argparse
import sys
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from core.agents import track
from core.agents.common import ACTIVE, Ctx, reported
from core.store import Store
from shared.contract import InboundEvent, OutboundMessage

IST = ZoneInfo("Asia/Kolkata")


def run_daily_check(group_id: str = "g_sakhi_01", as_of: date | None = None,
                    store: Store | None = None) -> list[OutboundMessage]:
    from core.orchestrator import _lock, default_store
    with _lock:
        store = store or default_store()
        group = store.get("groups", group_id)
        if not group:
            return []
        on = as_of or datetime.now(IST).date()
        leader = store.get("members", group["leader_member_id"])
        ev = InboundEvent(member_id=leader["member_id"], group_id=group_id, kind="text", lang=group["lang"],
                          text="[daily check]", ts=datetime.combine(on, time(9, 0), IST))
        ctx = Ctx(store, ev, leader)
        out = []
        with store.transaction():
            for order in store.find("orders", group_id=group_id):
                if order["status"] not in ACTIVE:
                    continue
                for a in store.find("assignments", order_id=order["order_id"]):
                    if not a["pieces"]:
                        continue
                    member = store.get("members", a["member_id"])
                    done = reported(store, order["order_id"], a["member_id"])
                    out += track.check_member(ctx, order, member, a, done, False, on=on)
        return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252; we print ₹ and →
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--group", default="g_sakhi_01")
    p.add_argument("--as-of", type=date.fromisoformat, help="YYYY-MM-DD (default: today in IST)")
    a = p.parse_args()
    msgs = run_daily_check(a.group, a.as_of)
    for m in msgs:
        print(f"→ {m.to_member_id}: {m.text}" + (f"  {[b.value for b in m.buttons]}" if m.buttons else ""))
    print(f"{len(msgs)} message(s).")


if __name__ == "__main__":
    main()
