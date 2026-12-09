"""A member's "My account" reply never names another member or shows another member's payout, at any point in the demo."""
import copy
import json
import re

from tests.helpers import NAME, ev
from core.orchestrator import handle_event
from core.store import MemoryStore
from shared.contract import InboundEvent

LEADER = "m_savitha"  # the leader also gets a group view by design; members must not


def _ask(store, mid):
    s = copy.deepcopy(store)  # asking must not change the demo run
    return handle_event(ev(mid, text="How much did I earn?", day=20), s), s


def test_account_reply_has_only_own_data_across_demo():
    store = MemoryStore()
    checked = 0
    for raw in json.load(open("demo/demo_order.json", encoding="utf-8")):
        handle_event(InboundEvent.model_validate(raw), store)
        for mid in NAME:
            if mid == LEADER:
                continue
            replies, s = _ask(store, mid)
            paid = [r for r in s.ledger_rows() if r["event_type"] == "payout_paid"]
            mine = {f"₹{r['payload']['amount']:,}" for r in paid if r["member_id"] == mid}
            others = {f"₹{r['payload']['amount']:,}" for r in paid if r["member_id"] != mid} - mine
            for r in replies:
                assert r.to_member_id == mid
                for other, name in NAME.items():
                    if other != mid:
                        assert not re.search(rf"\b{name}\b", r.text), (mid, r.text)
                for amt in others:
                    assert not re.search(re.escape(amt) + r"(?![\d,])", r.text), (mid, amt, r.text)
            checked += 1
    assert checked > 300
    # the payout really happened, so the amount checks above were exercised
    assert any(r["event_type"] == "payout_paid" for r in store.ledger_rows())
