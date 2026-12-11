"""Play the members who are not on a real phone, for the 3-phone demo (docs/DEMO_RUNBOOK.md).

    python -m core.script_members progress   # each scripted member reports about 60% of her pieces
    python -m core.script_members finish     # each scripted member reports the rest of her pieces
    python -m core.script_members votes      # 7 scripted members approve the payout

Everything goes through handle_event, exactly like a Telegram message. Run it while `python -m app` is up (SQLite
in WAL mode is shared), but not while someone is tapping. Replies to scripted members are printed, not sent.
"""
import argparse
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

os.environ["GEMINI_API_KEY"] = ""  # rules parser for these fixed sentences: saves the free Gemini quota for the phones

PHONES = ("m_savitha", "m_lakshmi", "m_rekha")  # leader + two members on real phones


def scripted(store, group_id):
    return [m for m in store.find("members", group_id=group_id) if m["member_id"] not in PHONES]


def _event(mid, group_id, text="", button=None):
    from shared.contract import InboundEvent
    return InboundEvent(member_id=mid, group_id=group_id, kind="button" if button else "text", text=text, lang="kn",
                        button_value=button, ts=datetime.now(ZoneInfo("Asia/Kolkata")).isoformat())


def run(cmd, store, group_id="g_sakhi_01", out=sys.stdout):
    from core.agents.common import reported
    from core.orchestrator import handle_event
    orders = sorted(store.find("orders", group_id=group_id), key=lambda o: o["created_at"])
    if not orders:
        raise SystemExit("No order yet: the leader places it from her phone first.")
    o = orders[-1]
    events = []
    for m in scripted(store, group_id):
        mid = m["member_id"]
        if cmd == "votes":
            events.append(_event(mid, group_id, button=f"approve_payout:{o['order_id']}"))
            continue
        a = store.get("assignments", f"a_{o['order_id']}_{mid}")
        pieces = a["pieces"] if a else 0
        left = pieces - reported(store, o["order_id"], mid)
        n = left if cmd == "finish" else min(left, round(pieces * 0.6))
        if n > 0:
            events.append(_event(mid, group_id, text=f"I finished {n} {o['product']}"))
    if cmd == "votes":
        from core.agents.pay import needed
        events = events[:needed(len(store.find("members", group_id=group_id)))]
    names = {m["member_id"]: m["name"] for m in store.find("members", group_id=group_id)}
    for ev in events:
        print(f"{names[ev.member_id]}: {ev.text or ev.button_value}", file=out)
        for r in handle_event(ev, store):
            print(f"   → {names.get(r.to_member_id, r.to_member_id)}: {r.text.splitlines()[0]}", file=out)
    return len(events)


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["progress", "finish", "votes"])
    p.add_argument("--sqlite", metavar="PATH", help="default: SQLITE_PATH from .env (data/sakhisutra.db)")
    a = p.parse_args(argv)
    from core import config
    from core.store import SQLiteStore
    n = run(a.cmd, SQLiteStore(a.sqlite or config.SQLITE_PATH))
    print(f"{n} scripted events sent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
