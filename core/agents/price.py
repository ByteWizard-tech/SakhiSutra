"""Price agent: cost breakdown in plain Python; text is a template (numbers never from the LLM)."""
import re
from datetime import timedelta

from core import config
from core.money import fmt_inr


def breakdown(quantity: int, *, material=None, labour_hours=None, hourly_wage=None,
              overhead=None, margin=None, guess=None) -> dict:
    material = config.MATERIAL_PER_PIECE if material is None else material
    labour_hours = config.LABOUR_HOURS_PER_PIECE if labour_hours is None else labour_hours
    hourly_wage = config.HOURLY_WAGE if hourly_wage is None else hourly_wage
    overhead = config.OVERHEAD_PER_PIECE if overhead is None else overhead
    margin = config.MARGIN_PER_PIECE if margin is None else margin
    guess = config.GUESS_PRICE_PER_PIECE if guess is None else guess
    labour = round(labour_hours * hourly_wage)
    fair = material + labour + overhead + margin
    return {"quantity": quantity, "material": material, "labour_hours": labour_hours,
            "hourly_wage": hourly_wage, "labour": labour, "overhead": overhead,
            "margin": margin, "fair": fair, "minimum": fair - margin,
            "quote_total": fair * quantity, "guess": guess,
            "uplift": (fair - guess) * quantity}


def explain(b: dict, product: str) -> str:
    hours = f"{b['labour_hours']:g}"
    text = (f"Fair price {fmt_inr(b['fair'])} per piece: material {fmt_inr(b['material'])}"
            f" + labour {hours} h × {fmt_inr(b['hourly_wage'])} = {fmt_inr(b['labour'])}"
            f" + overheads {fmt_inr(b['overhead'])} + group margin {fmt_inr(b['margin'])}."
            f" Minimum (no margin) {fmt_inr(b['minimum'])}."
            f" Quote for {b['quantity']} {product}: {fmt_inr(b['quote_total'])}.")
    if b["uplift"] > 0:
        text += f" A guess of {fmt_inr(b['guess'])} would lose {fmt_inr(b['uplift'])}."
    return text + " (Sample costs, illustrative.)"


# ---------- workflow ----------

def handle(ctx, action, target=None, fields=None):
    """new_order (fields) | approve_quote / change_quote (target=order) | reply (target=order)."""
    return {"new_order": _new_order, "approve_quote": _approve, "change_quote": _change,
            "reply": _set_price}[action](ctx, target, fields or {})


def _quote_msg(ctx, oid, text):
    return ctx.reply(text, speak=True, buttons=[("Approve", f"approve_quote:{oid}"), ("Change", f"change_quote:{oid}")])


def _new_order(ctx, _, f):
    if not ctx.is_leader:
        return [ctx.reply("Only the leader can start a new order.")]
    if not f.get("quantity") or not f.get("deadline_days"):
        return [ctx.reply("How many pieces, and in how many days?")]
    product = f.get("product") or "pieces"
    b = breakdown(f["quantity"])
    oid = f"o_{ctx.store.next_id('o')}"
    ev = ctx.ev
    ctx.store.put("orders", {
        "order_id": oid, "group_id": ev.group_id, "buyer": None, "product": product,
        "quantity": f["quantity"], "created_at": ev.ts.isoformat(),
        "deadline": (ev.ts.date() + timedelta(days=f["deadline_days"])).isoformat(),
        "material_per_piece": b["material"], "labour_hours_per_piece": b["labour_hours"],
        "hourly_wage": b["hourly_wage"], "overhead_per_piece": b["overhead"],
        "margin_per_piece": b["margin"], "quoted_price_per_piece": b["fair"], "labour_per_piece": b["labour"],
        "status": "draft", "delivered_at": None, "awaiting": None})
    ctx.log("quote_proposed", oid, b)
    return [_quote_msg(ctx, oid, explain(b, product))]


def _set_price(ctx, order, _):
    n = re.search(r"\d+", ctx.ev.text)
    if not n:
        return [ctx.reply("Please say the new price per piece, for example 280.")]
    p = int(n.group())
    b = breakdown(order["quantity"])
    try:
        labour, margin = rescale(b, p)
    except ValueError:
        return [ctx.reply(f"{fmt_inr(p)} does not cover material and overheads "
                          f"({fmt_inr(b['material'] + b['overhead'])} per piece). Please say a higher price.")]
    order.update(quoted_price_per_piece=p, labour_per_piece=labour, margin_per_piece=margin,
                 awaiting=None, awaiting_since=None)
    ctx.store.put("orders", order)
    ctx.log("quote_proposed", order["order_id"], {"price_per_piece": p, "labour": labour, "margin": margin,
                                                  "set_by": "leader"})
    diff = b["fair"] - p
    note = (f" This is {fmt_inr(diff)} below the fair price." if diff > 0
            else f" This is {fmt_inr(-diff)} above the fair price." if diff < 0 else "")
    text = (f"Quote set to {fmt_inr(p)} per piece by the leader: {fmt_inr(p * order['quantity'])}"
            f" for {order['quantity']}. Fair price was {fmt_inr(b['fair'])}.{note}"
            f" Labour becomes {fmt_inr(labour)} per piece and group margin {fmt_inr(margin)}:"
            f" both change in proportion to the price; material and overheads stay the same.")
    return [_quote_msg(ctx, order["order_id"], text)]


def rescale(b: dict, price: int) -> tuple[int, int]:
    """Leader price change: material and overhead are real costs and stay fixed; what is left is shared
    between labour and margin in the fair-price proportion. Returns (labour, margin) per piece."""
    left = price - b["material"] - b["overhead"]
    if left <= 0:
        raise ValueError("price does not cover material and overhead")
    labour = round(b["labour"] * left / (b["labour"] + b["margin"]))
    return labour, left - labour


def _approve(ctx, order, _):
    from core.agents import split  # hand-off: approved quote -> Split agent
    if order["status"] != "draft":
        return [ctx.reply("Already approved.")]
    order.update(status="quote_approved", awaiting=None, awaiting_since=None)
    ctx.store.put("orders", order)
    p = order["quoted_price_per_piece"]
    ctx.log("quote_approved", order["order_id"], {"price_per_piece": p, "total": p * order["quantity"]}, ctx.mid)
    return split.propose(ctx, order)


def _change(ctx, order, _):
    if order["status"] != "draft":
        return [ctx.reply("Already approved.")]
    order.update(awaiting="price", awaiting_since=ctx.ev.ts.isoformat())
    ctx.store.put("orders", order)
    return [ctx.reply("What price per piece should we quote?")]
