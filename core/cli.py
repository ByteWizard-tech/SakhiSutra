"""Replay a list of InboundEvents without Telegram.

    python -m core.cli demo/demo_order.json                    # fresh in-memory store
    python -m core.cli demo/demo_order.json --sqlite data/x.db # replay into an empty SQLite file
"""
import argparse
import json
import sys

from core.ledger import verify_chain
from core.orchestrator import handle_event
from core.store import MemoryStore, SQLiteStore
from shared.contract import InboundEvent


def run(path: str, out=sys.stdout, store=None):
    store = store if store is not None else MemoryStore()
    names = {m["member_id"]: m["name"] for m in store.find("members")}
    for raw in json.load(open(path, encoding="utf-8")):
        ev = InboundEvent.model_validate(raw)
        said = ev.button_value and f"[taps {ev.button_value}]" or (ev.photo_url and "[sends photo]") or ev.text
        print(f"\n{ev.ts:%d %b %H:%M}  {names.get(ev.member_id, ev.member_id)} ({ev.kind}): {said}", file=out)
        for m in handle_event(ev, store):
            voice = " 🔊" if m.speak else ""
            print(f"   → {names.get(m.to_member_id, m.to_member_id)}{voice}: "
                  + m.text.replace("\n", "\n       "), file=out)
            if m.buttons:
                print("       [" + "] [".join(f"{b.label}: {b.value}" for b in m.buttons) + "]", file=out)
    rows = store.ledger_rows()
    ok, bad = verify_chain(rows)
    print(f"\nLedger: {len(rows)} rows, chain " + ("verified ✓" if ok else f"BROKEN at seq {bad}"), file=out)
    return store


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252; we print ₹ and →
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("events", help="JSON file with a list of InboundEvents")
    p.add_argument("--sqlite", metavar="PATH", help="replay into this SQLite file (must have no orders yet)")
    a = p.parse_args()
    store = None
    if a.sqlite:
        store = SQLiteStore(a.sqlite)
        if store.find("orders"):
            sys.exit(f"{a.sqlite} already has orders; the demo expects o_1. Use a new file or "
                     f"`SQLITE_PATH={a.sqlite} python -m core.db init --reset`.")
    ok, _ = verify_chain(run(a.events, store=store).ledger_rows())
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
