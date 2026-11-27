"""Orchestrator: dispatch only (docs/APP_FLOW.md §1). Maths lives in agents/."""
import re
from datetime import date, timedelta

from core import config, ledger
from core.agents import price, split
from core.intents import parse_intent
from core.money import fmt_inr, short_date, spoken_day
from core.store import Store, make_store
from shared.contract import Button, InboundEvent, OutboundMessage, parse_button

_default_store: Store | None = None

HELP = "Sorry, I did not understand. You can say: new order, progress, or how much I earned."


def handle_event(event: InboundEvent, store: Store | None = None) -> list[OutboundMessage]:
    global _default_store
    if store is None:
        _default_store = _default_store or make_store()
        store = _default_store
    member = store.get("members", event.member_id)
    if not member or member["group_id"] != event.group_id:
        return [_msg(event.member_id, "You are not registered in this group. Please ask your leader.")]
    ctx = (store, event, member)
    if event.kind == "button":
        return _on_button(*ctx)
    if event.kind == "photo":
        return [_msg(member["member_id"], "Photo received. Quality check is coming soon.")]  # Check agent: Phase 3
    if _is_leader(member) and (pending := _awaiting(store, event.group_id)):
        return pending(*ctx)
    parsed = parse_intent(event.text)
    handler = {"new_order": _new_order}.get(parsed["intent"])  # progress/account: Phase 3
    return handler(*ctx, parsed["fields"]) if handler else [_msg(member["member_id"], HELP)]


# ---------- helpers ----------

def _msg(to, text, speak=False, buttons=()):
    return OutboundMessage(to_member_id=to, text=text, speak=speak,
                           buttons=[Button(label=l, value=v) for l, v in buttons])


def _is_leader(m):
    return m["role"] == "leader"


def _log(store, ev, event_type, entity_id, payload, member_id=None):
    ledger.append(store.ledger, ts=ev.ts.isoformat(), group_id=ev.group_id, event_type=event_type,
                  entity_id=entity_id, payload=payload, member_id=member_id)


def _members(store, group_id):
    return store.find("members", group_id=group_id)


def _dates(order):
    start = date.fromisoformat(order["created_at"][:10])
    deadline = date.fromisoformat(order["deadline"])
    due = deadline - timedelta(days=config.QC_BUFFER_DAYS)
    return due, (due - start).days


def _awaiting(store, group_id):
    for o in store.find("orders", group_id=group_id):
        if o.get("awaiting") == "price":
            return lambda s, e, m: _set_price(s, e, m, o)
        if o.get("awaiting") == "split":
            return lambda s, e, m: _override_split(s, e, m, o)
    return None


# ---------- price ----------

def _new_order(store, ev, member, f):
    mid = member["member_id"]
    if not _is_leader(member):
        return [_msg(mid, "Only the leader can start a new order.")]
    if not f.get("quantity") or not f.get("deadline_days"):
        return [_msg(mid, "How many pieces, and in how many days?")]
    product = f.get("product") or "pieces"
    b = price.breakdown(f["quantity"])
    oid = f"o_{len(store.find('orders')) + 1}"
    created = ev.ts.date()
    store.put("orders", {
        "order_id": oid, "group_id": ev.group_id, "buyer": None, "product": product,
        "quantity": f["quantity"], "created_at": ev.ts.isoformat(),
        "deadline": (created + timedelta(days=f["deadline_days"])).isoformat(),
        "material_per_piece": b["material"], "labour_hours_per_piece": b["labour_hours"],
        "hourly_wage": b["hourly_wage"], "overhead_per_piece": b["overhead"],
        "margin_per_piece": b["margin"], "quoted_price_per_piece": b["fair"],
        "status": "draft", "delivered_at": None, "awaiting": None})
    _log(store, ev, "quote_proposed", oid, b)
    return [_quote_msg(mid, oid, price.explain(b, product))]


def _quote_msg(to, oid, text):
    return _msg(to, text, buttons=[("Approve", f"approve_quote:{oid}"), ("Change", f"change_quote:{oid}")])


def _set_price(store, ev, member, order):
    n = re.search(r"\d+", ev.text)
    if not n:
        return [_msg(member["member_id"], "Please say the new price per piece, for example 280.")]
    p = int(n.group())
    b = price.breakdown(order["quantity"])
    order.update(quoted_price_per_piece=p, awaiting=None)
    store.put("orders", order)
    _log(store, ev, "quote_proposed", order["order_id"], {"price_per_piece": p, "set_by": "leader"})
    note = f" This is {fmt_inr(b['fair'] - p)} below the fair price." if p < b["fair"] else ""
    if p < b["minimum"]:
        note += f" It is below the minimum {fmt_inr(b['minimum'])}, so the group margin is gone."
    text = (f"Quote set to {fmt_inr(p)} per piece by the leader: {fmt_inr(p * order['quantity'])}"
            f" for {order['quantity']}. Fair price was {fmt_inr(b['fair'])}.{note}")
    return [_quote_msg(member["member_id"], order["order_id"], text)]


# ---------- split ----------

def _propose_split(store, ev, order, fixed=None):
    members = _members(store, ev.group_id)
    due, days = _dates(order)
    shares = split.allocate(order["quantity"], members, days, fixed)
    names = {m["member_id"]: m["name"] for m in members}
    for mid, pieces in shares.items():
        store.put("assignments", {
            "assignment_id": f"a_{order['order_id']}_{mid}", "order_id": order["order_id"],
            "member_id": mid, "pieces": pieces, "due_date": due.isoformat(),
            "overridden": mid in (fixed or {})})
    _log(store, ev, "split_proposed", order["order_id"], {"shares": shares, "working_days": days})
    lines = "\n".join(f"{names[mid]}: {p}" + (" (set by leader)" if mid in (fixed or {}) else "")
                      for mid, p in shares.items())
    text = (f"Proposed split of {order['quantity']} {order['product']}, due {short_date(due)}."
            f" Split by each member's daily capacity over {days} working days.\n{lines}"
            + split.capacity_note(order["quantity"], members, days))
    oid = order["order_id"]
    return [_msg(ev.member_id, text, buttons=[("Approve", f"approve_split:{oid}"),
                                               ("Change", f"change_split:{oid}")])]


def _override_split(store, ev, member, order):
    m = re.match(r"\s*([A-Za-z]+)\D*(\d+)", ev.text)
    target = m and next((x for x in _members(store, ev.group_id)
                         if x["name"].lower() == m.group(1).lower()), None)
    if not target:
        return [_msg(member["member_id"], "Please say the name and pieces, for example: Lakshmi 30.")]
    fixed = {a["member_id"]: a["pieces"] for a in store.find("assignments", order_id=order["order_id"])
             if a["overridden"]}
    fixed[target["member_id"]] = int(m.group(2))
    try:
        out = _propose_split(store, ev, order, fixed)
    except ValueError:
        return [_msg(member["member_id"], f"That is more than the {order['quantity']} pieces in the order.")]
    order["awaiting"] = None
    store.put("orders", order)
    return out


# ---------- buttons ----------

def _on_button(store, ev, member):
    try:
        action, oid = parse_button(ev.button_value or "")
    except ValueError:
        return [_msg(member["member_id"], HELP)]
    if not _is_leader(member):
        return [_msg(member["member_id"], "Only the leader can do this.")]
    order = store.get("orders", oid)
    handler = BUTTONS.get(action)
    if not order or order["group_id"] != ev.group_id or not handler:
        return [_msg(member["member_id"], "That item was not found.")]
    return handler(store, ev, member, order)


def _approve_quote(store, ev, member, order):
    if order["status"] != "draft":
        return [_msg(member["member_id"], "Already approved.")]
    order.update(status="quote_approved", awaiting=None)
    store.put("orders", order)
    p = order["quoted_price_per_piece"]
    _log(store, ev, "quote_approved", order["order_id"],
         {"price_per_piece": p, "total": p * order["quantity"]}, member["member_id"])
    return _propose_split(store, ev, order)


def _change_quote(store, ev, member, order):
    if order["status"] != "draft":
        return [_msg(member["member_id"], "Already approved.")]
    order["awaiting"] = "price"
    store.put("orders", order)
    return [_msg(member["member_id"], "What price per piece should we quote?")]


def _approve_split(store, ev, member, order):
    if order["status"] != "quote_approved":
        return [_msg(member["member_id"], "Already approved." if order["status"] != "draft"
                     else "Please approve the quote first.")]
    order.update(status="split_approved", awaiting=None)
    store.put("orders", order)
    assigns = store.find("assignments", order_id=order["order_id"])
    _log(store, ev, "split_approved", order["order_id"],
         {a["member_id"]: a["pieces"] for a in assigns}, member["member_id"])
    out = []
    for a in assigns:
        if not a["pieces"]:
            continue
        m = store.get("members", a["member_id"])
        _log(store, ev, "assigned", a["assignment_id"], {"pieces": a["pieces"], "due_date": a["due_date"]},
             a["member_id"])
        out.append(_msg(a["member_id"], f"{m['name']}, {a['pieces']} {order['product']} for you."
                        f" Please deliver by {spoken_day(date.fromisoformat(a['due_date']))}.", speak=True))
    out.append(_msg(member["member_id"], f"Split approved. Tasks sent to {len(out)} members."))
    return out


def _change_split(store, ev, member, order):
    if order["status"] != "quote_approved":
        return [_msg(member["member_id"], "The split can only be changed before it is approved.")]
    order["awaiting"] = "split"
    store.put("orders", order)
    return [_msg(member["member_id"], "Whose pieces should change? Say the name and pieces, for example: Lakshmi 30.")]


BUTTONS = {"approve_quote": _approve_quote, "change_quote": _change_quote,
           "approve_split": _approve_split, "change_split": _change_split}
