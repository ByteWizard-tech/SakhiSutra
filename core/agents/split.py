"""Split agent: pieces proportional to capacity x working days; exact sum; leader overrides fixed."""
from datetime import date

from core import config

from core.agents.common import dates, msg, name_and_number
from core.money import short_date, spoken_day


def allocate(quantity: int, members: list[dict], working_days: int,
             fixed: dict[str, int] | None = None) -> dict[str, int]:
    fixed = dict(fixed or {})
    if sum(fixed.values()) > quantity:
        raise ValueError("fixed pieces exceed order quantity")
    rest = [m for m in members if m["member_id"] not in fixed]
    left = quantity - sum(fixed.values())
    if not rest:
        if left:
            raise ValueError("no members left to take remaining pieces")
        return fixed
    weights = {m["member_id"]: m["capacity_per_day"] * max(working_days, 1) for m in rest}
    total = sum(weights.values())
    shares = {mid: left * w // total for mid, w in weights.items()}
    # remainder: one piece each, highest capacity first, ties by member_id
    order = sorted(rest, key=lambda m: (-m["capacity_per_day"], m["member_id"]))
    for i in range(left - sum(shares.values())):
        shares[order[i % len(order)]["member_id"]] += 1
    shares.update(fixed)
    assert sum(shares.values()) == quantity
    return shares


def capacity_note(quantity: int, members: list[dict], working_days: int) -> str:
    cap = sum(m["capacity_per_day"] for m in members) * working_days
    if cap < quantity:
        return f" Not enough capacity: short by {quantity - cap} pieces. Consider a longer deadline."
    if cap < quantity * config.CAPACITY_TIGHT_FACTOR:
        return f" Group capacity is {cap} in {working_days} days; tight."
    return ""


# ---------- workflow ----------

def handle(ctx, action, target=None, fields=None):
    """approve_split / change_split / reply (target=order)."""
    return {"approve_split": _approve, "change_split": _change, "reply": _override}[action](ctx, target)


def propose(ctx, order, fixed=None):
    members = ctx.members()
    due, days = dates(order)
    shares = allocate(order["quantity"], members, days, fixed)
    names = ctx.names()
    for mid, pieces in shares.items():
        ctx.store.put("assignments", {
            "assignment_id": f"a_{order['order_id']}_{mid}", "order_id": order["order_id"],
            "member_id": mid, "pieces": pieces, "due_date": due.isoformat(),
            "overridden": mid in (fixed or {})})
    ctx.log("split_proposed", order["order_id"], {"shares": shares, "working_days": days})
    lines = "\n".join(f"{names[mid]}: {p}" + (" (set by leader)" if mid in (fixed or {}) else "")
                      for mid, p in shares.items())
    text = (f"Proposed split of {order['quantity']} {order['product']}, due {short_date(due)}."
            f" Split by each member's daily capacity over {days} working days.\n{lines}"
            + capacity_note(order["quantity"], members, days))
    oid = order["order_id"]
    return [ctx.reply(text, speak=True, buttons=[("Approve", f"approve_split:{oid}"), ("Change", f"change_split:{oid}")])]


def _override(ctx, order):
    nn = name_and_number(ctx.ev.text)
    target = nn and next((x for x in ctx.members() if x["name"].lower() == nn[0]), None)
    if not target:
        return [ctx.reply("Please say the name and pieces, for example: Lakshmi 30.")]
    fixed = {a["member_id"]: a["pieces"] for a in ctx.store.find("assignments", order_id=order["order_id"])
             if a["overridden"]}
    fixed[target["member_id"]] = nn[1]
    try:
        out = propose(ctx, order, fixed)
    except ValueError:
        return [ctx.reply(f"That is more than the {order['quantity']} pieces in the order.")]
    order.update(awaiting=None, awaiting_since=None)
    ctx.store.put("orders", order)
    return out


def _approve(ctx, order):
    if order["status"] != "quote_approved":
        return [ctx.reply("Already approved." if order["status"] != "draft" else "Please approve the quote first.")]
    order.update(status="split_approved", awaiting=None, awaiting_since=None)
    ctx.store.put("orders", order)
    assigns = ctx.store.find("assignments", order_id=order["order_id"])
    ctx.log("split_approved", order["order_id"], {a["member_id"]: a["pieces"] for a in assigns}, ctx.mid)
    out = []
    for a in assigns:
        if not a["pieces"]:
            continue
        m = ctx.store.get("members", a["member_id"])
        ctx.log("assigned", a["assignment_id"], {"pieces": a["pieces"], "due_date": a["due_date"]}, a["member_id"])
        out.append(msg(a["member_id"], f"{m['name']}, {a['pieces']} {order['product']} for you."
                       f" Please deliver by {spoken_day(date.fromisoformat(a['due_date']))}.", speak=True))
    out.append(ctx.reply(f"Split approved. Tasks sent to {len(out)} members."))
    return out


def _change(ctx, order):
    if order["status"] != "quote_approved":
        return [ctx.reply("The split can only be changed before it is approved.")]
    order.update(awaiting="split", awaiting_since=ctx.ev.ts.isoformat())
    ctx.store.put("orders", order)
    return [ctx.reply("Whose pieces should change? Say the name and pieces, for example: Lakshmi 30.")]
