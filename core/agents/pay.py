"""Pay agent: shares from accepted pieces x labour per piece. Margin/overhead not distributed (NOT DECIDED)."""
from core import config
from core.agents.common import ACTIVE, msg, name_and_number, rejected, reported
from core.money import fmt_inr


def labour_per_piece(order: dict) -> int:
    """Stored on the order (rescaled when the leader changes the price); older rows fall back to hours x wage."""
    if order.get("labour_per_piece") is not None:
        return order["labour_per_piece"]
    return round(float(order["labour_hours_per_piece"]) * order["hourly_wage"])


def accepted(assigned: int, reported: int, rejected_pieces: int) -> int:
    return max(min(assigned, reported) - rejected_pieces, 0)


def shares(accepted_by_member: dict[str, int], rate: int, overrides: dict[str, int] | None = None) -> dict[str, int]:
    out = {mid: n * rate for mid, n in accepted_by_member.items()}
    out.update(overrides or {})
    return out


# ---------- workflow ----------

def handle(ctx, action, target=None, fields=None):
    """approve_payout / change_payout / reply (target=order)."""
    return {"approve_payout": _approve, "change_payout": _change, "reply": _override}[action](ctx, target)


def accepted_map(store, order):
    return {a["member_id"]: accepted(a["pieces"], reported(store, order["order_id"], a["member_id"]),
                                     rejected(store, order["order_id"], a["member_id"]))
            for a in store.find("assignments", order_id=order["order_id"]) if a["pieces"]}


def maybe_deliver(ctx, order):
    """All pieces reported and no open flags -> delivered, propose payout."""
    store = ctx.store
    if order["status"] not in ACTIVE:
        return []
    assigns = [a for a in store.find("assignments", order_id=order["order_id"]) if a["pieces"]]
    if sum(min(a["pieces"], reported(store, order["order_id"], a["member_id"])) for a in assigns) < order["quantity"]:
        return []
    if store.find("quality_flags", order_id=order["order_id"], status="open"):
        return []
    order.update(status="delivered", delivered_at=ctx.ev.ts.date().isoformat())
    store.put("orders", order)
    for mid, n in accepted_map(store, order).items():
        ctx.log("units_accepted", f"a_{order['order_id']}_{mid}", {"pieces": n}, mid)
    ctx.log("delivered", order["order_id"], {"delivered_at": order["delivered_at"],
                                             "on_time": order["delivered_at"] <= order["deadline"]})
    return propose(ctx, order)


def propose(ctx, order):
    rate = labour_per_piece(order)
    acc = accepted_map(ctx.store, order)
    sh = shares(acc, rate, order.get("payout_overrides"))
    total = sum(sh.values())
    ctx.log("payout_proposed", order["order_id"], {"shares": sh, "rate": rate, "total": total})
    names = ctx.names()
    lines = "\n".join(f"{names[mid]}: {acc[mid]} × {fmt_inr(rate)} = {fmt_inr(v)}"
                      + (" (set by leader)" if mid in (order.get("payout_overrides") or {}) else "")
                      for mid, v in sh.items())
    oid = order["order_id"]
    return [msg(ctx.leader_id(), f"All {order['quantity']} {order['product']} delivered. Proposed payout: accepted pieces"
                f" × {fmt_inr(rate)} labour each. Total {fmt_inr(total)}.\n{lines}",
                buttons=[("Approve", f"approve_payout:{oid}"), ("Change", f"change_payout:{oid}")])]


def _approve(ctx, order):
    store = ctx.store
    if order["status"] == "paid":
        return [ctx.reply("Already approved.")]
    if order["status"] != "delivered":
        return [ctx.reply("The order is not delivered yet.")]
    if config.APPROVAL_RULE != "leader":
        raise NotImplementedError("only APPROVAL_RULE=leader is built")  # majority: NOT DECIDED
    if n := len(store.find("quality_flags", order_id=order["order_id"], status="open")):
        return [ctx.reply(f"Resolve {n} open quality flags first.")]
    rate = labour_per_piece(order)
    acc = accepted_map(store, order)
    sh = shares(acc, rate, order.get("payout_overrides"))
    total = sum(sh.values())
    ctx.log("payout_approved", order["order_id"], {"shares": sh, "total": total, "rule": config.APPROVAL_RULE}, ctx.mid)
    out = []
    for m_id, amount in sh.items():  # the only place payout_paid is written
        ctx.log("payout_paid", f"a_{order['order_id']}_{m_id}", {"amount": amount, "accepted": acc[m_id], "rate": rate}, m_id)
        m = store.get("members", m_id)
        out.append(msg(m_id, f"{m['name']}, your payment of {fmt_inr(amount)} is approved"
                       f" ({acc[m_id]} {order['product']} × {fmt_inr(rate)}).", speak=True))
    pieces = sum(acc.values())
    fund, reserve = order["margin_per_piece"] * pieces, order["overhead_per_piece"] * pieces
    ctx.log("group_fund", order["order_id"], {"amount": fund, "margin_per_piece": order["margin_per_piece"], "pieces": pieces})
    ctx.log("overhead_reserved", order["order_id"],
            {"amount": reserve, "overhead_per_piece": order["overhead_per_piece"], "pieces": pieces})
    order.update(status="paid", awaiting=None, awaiting_since=None)
    store.put("orders", order)
    out.append(ctx.reply(f"Payout approved: {fmt_inr(total)} to {len(sh)} members. Group fund {fmt_inr(fund)}"
                         f" ({pieces} × {fmt_inr(order['margin_per_piece'])} margin); overhead reserved {fmt_inr(reserve)}"
                         f" ({pieces} × {fmt_inr(order['overhead_per_piece'])})."))
    return out


def fund_totals(ledger_rows, order_id) -> dict:
    """group_fund and overhead_reserved for one order, from the ledger (0 before payout)."""
    out = {"group_fund": 0, "overhead_reserved": 0}
    for r in ledger_rows:
        if r["entity_id"] == order_id and r["event_type"] in out:
            out[r["event_type"]] += r["payload"]["amount"]
    return out


def _change(ctx, order):
    if order["status"] != "delivered":
        return [ctx.reply("The payout can only be changed before it is approved.")]
    order.update(awaiting="payout", awaiting_since=ctx.ev.ts.isoformat())
    ctx.store.put("orders", order)
    return [ctx.reply("Whose payment should change? Say the name and amount, for example: Lakshmi 3500.")]


def _override(ctx, order):
    nn = name_and_number(ctx.ev.text)
    target = nn and next((x for x in ctx.members() if x["name"].lower() == nn[0]), None)
    if not target or target["member_id"] not in accepted_map(ctx.store, order):
        return [ctx.reply("Please say the name and amount, for example: Lakshmi 3500.")]
    order["payout_overrides"] = {**(order.get("payout_overrides") or {}), target["member_id"]: nn[1]}
    order.update(awaiting=None, awaiting_since=None)
    ctx.store.put("orders", order)
    return propose(ctx, order)
