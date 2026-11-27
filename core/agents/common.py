"""Shared context and helpers for agent workflows. No pricing or payout maths here."""
from dataclasses import dataclass
from datetime import date, timedelta

from core import config, ledger
from core.store import Store
from shared.contract import Button, InboundEvent, OutboundMessage

ACTIVE = ("split_approved", "in_production")


def msg(to, text, speak=False, buttons=()) -> OutboundMessage:
    return OutboundMessage(to_member_id=to, text=text, speak=speak,
                           buttons=[Button(label=l, value=v) for l, v in buttons])


@dataclass
class Ctx:
    """One event being handled: the store, the event and the sender's member row."""
    store: Store
    ev: InboundEvent
    member: dict

    @property
    def mid(self) -> str:
        return self.member["member_id"]

    @property
    def is_leader(self) -> bool:
        return self.member["role"] == "leader"

    def reply(self, text, speak=False, buttons=()) -> OutboundMessage:
        return msg(self.mid, text, speak, buttons)

    def log(self, event_type, entity_id, payload, member_id=None) -> dict:
        return ledger.append(self.store.ledger, ts=self.ev.ts.isoformat(), group_id=self.ev.group_id,
                             event_type=event_type, entity_id=entity_id, payload=payload, member_id=member_id)

    def members(self) -> list[dict]:
        return self.store.find("members", group_id=self.ev.group_id)

    def names(self) -> dict[str, str]:
        return {m["member_id"]: m["name"] for m in self.members()}

    def leader_id(self) -> str:
        return self.store.get("groups", self.ev.group_id)["leader_member_id"]


def dates(order) -> tuple[date, int]:
    """(member due date, working days) for an order."""
    start = date.fromisoformat(order["created_at"][:10])
    due = date.fromisoformat(order["deadline"]) - timedelta(days=config.QC_BUFFER_DAYS)
    return due, (due - start).days


def reported(store, order_id, member_id) -> int:
    return sum(p["pieces"] for p in store.find("progress", order_id=order_id, member_id=member_id))


def rejected(store, order_id, member_id) -> int:
    return sum(f["pieces"] for f in store.find("quality_flags", order_id=order_id, member_id=member_id,
                                               status="rejected_by_group"))


def active_assignment(store, member):
    """Latest active order where this member has pieces: (order, assignment) or (None, None)."""
    orders = [o for o in store.find("orders", group_id=member["group_id"]) if o["status"] in ACTIVE]
    for o in sorted(orders, key=lambda o: o["created_at"], reverse=True):
        a = store.get("assignments", f"a_{o['order_id']}_{member['member_id']}")
        if a and a["pieces"]:
            return o, a
    return None, None


def name_and_number(text):
    """'Lakshmi 30' -> ('lakshmi', 30) or None."""
    import re
    m = re.match(r"\s*([A-Za-z]+)\D*(\d+)", text or "")
    return (m.group(1).lower(), int(m.group(2))) if m else None
