"""Replay a list of InboundEvents without Telegram: python -m core.cli demo/demo_order.json"""
import argparse
import json
import sys

from core.ledger import verify_chain
from core.orchestrator import handle_event
from core.store import MemoryStore
from shared.contract import InboundEvent


def run(path: str, out=sys.stdout) -> MemoryStore:
    store = MemoryStore()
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
    ok, bad = verify_chain(store.ledger)
    print(f"\nLedger: {len(store.ledger)} rows, chain " + ("verified ✓" if ok else f"BROKEN at seq {bad}"), file=out)
    return store


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("events", help="JSON file with a list of InboundEvents")
    ok, _ = verify_chain(run(p.parse_args().events).ledger)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
