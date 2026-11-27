"""Orchestrator: understand the message, route to one of five agents (+ account). No maths here.

Routing table: docs/AGENTS_ARCHITECTURE.md.
"""
from core.agents import account, check, pay, price, split, track
from core.agents.common import Ctx, msg
from core.intents import parse_intent
from core.store import Store, make_store
from shared.contract import InboundEvent, OutboundMessage, parse_button

HELP = "Sorry, I did not understand. You can say: new order, progress, or how much I earned."

INTENT_AGENTS = {"new_order": price, "progress_update": track, "account_query": account}
BUTTON_AGENTS = {"approve_quote": price, "change_quote": price,
                 "approve_split": split, "change_split": split,
                 "accept_reallocation": track, "reject_reallocation": track,
                 "accept_flag": check, "approve_photo": check, "reject_flag": check,
                 "approve_payout": pay, "change_payout": pay}
REPLY_AGENTS = {"price": price, "split": split, "payout": pay}  # orders.awaiting -> agent
ENTITY_TABLE = {"o": "orders", "r": "reallocations", "f": "quality_flags"}

_default_store: Store | None = None


def default_store() -> Store:
    """The store handle_event uses when none is passed (shared with core/api.py)."""
    global _default_store
    _default_store = _default_store or make_store()
    return _default_store


def handle_event(event: InboundEvent, store: Store | None = None) -> list[OutboundMessage]:
    store = store or default_store()
    member = store.get("members", event.member_id)
    if not member or member["group_id"] != event.group_id:
        return [msg(event.member_id, "You are not registered in this group. Please ask your leader.")]
    ctx = Ctx(store, event, member)
    if event.kind == "button":
        return _route_button(ctx)
    if event.kind == "photo":
        return check.handle(ctx, "photo")
    if ctx.is_leader and (order := _awaiting(ctx)):
        return REPLY_AGENTS[order["awaiting"]].handle(ctx, "reply", order)
    parsed = parse_intent(event.text)
    agent = INTENT_AGENTS.get(parsed["intent"])
    return agent.handle(ctx, parsed["intent"], None, parsed["fields"]) if agent else [ctx.reply(HELP)]


def _awaiting(ctx):
    return next((o for o in ctx.store.find("orders", group_id=ctx.ev.group_id) if o.get("awaiting")), None)


def _route_button(ctx):
    try:
        action, eid = parse_button(ctx.ev.button_value or "")
    except ValueError:
        return [ctx.reply(HELP)]
    if not ctx.is_leader:
        return [ctx.reply("Only the leader can do this.")]
    row = ctx.store.get(ENTITY_TABLE.get(eid.split("_")[0], "orders"), eid)
    order = row and (row if eid.startswith("o_") else ctx.store.get("orders", row["order_id"]))
    agent = BUTTON_AGENTS.get(action)
    if not order or order["group_id"] != ctx.ev.group_id or not agent:
        return [ctx.reply("That item was not found.")]
    return agent.handle(ctx, action, row)
