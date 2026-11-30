"""Which replies are spoken (FRONTEND_GUIDELINES rule 8), across the whole demo arc."""
import json
from pathlib import Path

from core.orchestrator import handle_event
from core.store import MemoryStore
from shared.contract import InboundEvent

DEMO = Path(__file__).parent.parent / "demo" / "demo_order.json"

SPOKEN = ["Fair price ₹300 per piece", "Proposed split of 500", "for you. Please deliver by",
          "is behind:", "moved to", "more cotton kurtas for you", "Check for Meena", "Proposed payout",
          "your share is", "Payout approved by", "You earned ₹3,600", "reported a delay", "Noted"]
TEXT_ONLY = ["Split approved. Tasks sent", "Thank you.", "Done. Moved", "sample accepted"]


def _all_messages():
    s, out = MemoryStore(), []
    for e in json.loads(DEMO.read_text(encoding="utf-8")):
        out += handle_event(InboundEvent(**e), s)
    return out


def test_spoken_and_text_replies():
    msgs = _all_messages()
    for frag in SPOKEN:
        hits = [m for m in msgs if frag in m.text]
        assert hits, frag
        assert all(m.speak for m in hits), frag
    for frag in TEXT_ONLY:
        hits = [m for m in msgs if frag in m.text]
        assert hits and not any(m.speak for m in hits), frag
