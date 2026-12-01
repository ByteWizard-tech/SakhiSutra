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
    """approve_payout / change_payout / query_payout / reply (target=order)."""
    return {"approve_payout": _approve, "change_payout": _change, "query_payout": _query,
            "reply": _override}[action](ctx, target)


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
    if order.get("payout_paused"):
        order["payout_paused"] = False  # a new proposal answers the query
        ctx.store.put("orders", order)
    rule = "Needs the leader's approval." if config.APPROVAL_RULE == "leader" else (
        f"Needs the leader's approval plus {needed(len(names))} member approvals (more than half of the {len(names)}).")
    out = [msg(ctx.leader_id(), f"All {order['quantity']} {order['product']} delivered. Proposed payout: accepted pieces"
               f" × {fmt_inr(rate)} labour each. Total {fmt_inr(total)}. {rule}\n{lines}", speak=True,
               buttons=[("Approve", f"approve_payout:{oid}"), ("Change", f"change_payout:{oid}")])]
    if config.APPROVAL_RULE == "majority":  # each member sees only her own line
        out += [msg(mid, f"{names[mid]}, your share is {fmt_inr(v)} ({acc[mid]} × {fmt_inr(rate)}). "
                    "Do you approve the group payout?", speak=True,
                    buttons=[("Approve", f"approve_payout:{oid}"), ("Query", f"query_payout:{oid}")])
                for mid, v in sh.items() if mid != ctx.leader_id()]
    return out


def _votes(ctx, order) -> set[str]:
    """Members who approved since the latest payout proposal."""
    rows = [r for r in ctx.store.ledger_rows() if r["entity_id"] == order["order_id"]]
    last = max((r["seq"] for r in rows if r["event_type"] == "payout_proposed"), default=0)
    return {r["member_id"] for r in rows if r["event_type"] == "payout_vote" and r["seq"] > last}


def needed(group_size: int) -> int:
    """Member approvals needed besides the leader's: more than half of the group's members."""
    return group_size // 2 + 1


def _approve(ctx, order):
    store = ctx.store
    if order["status"] == "paid":
        return [ctx.reply("Already approved.")]
    if order["status"] != "delivered":
        return [ctx.reply("The order is not delivered yet.")]
    rule = config.APPROVAL_RULE
    if rule not in ("leader", "majority"):
        raise ValueError(f"unknown APPROVAL_RULE={rule!r}")
    if rule == "leader" and not ctx.is_leader:
        return [ctx.reply("Only the leader can do this.")]
    if n := len(store.find("quality_flags", order_id=order["order_id"], status="open")):
        return [ctx.reply(f"Resolve {n} open quality flags first.")]
    votes = _votes(ctx, order)
    if ctx.mid in votes:
        return [ctx.reply("You have already approved this payout.")]
    ctx.log("payout_vote", order["order_id"], {"vote": "approve", "rule": rule}, ctx.mid)
    votes.add(ctx.mid)
    if ctx.is_leader and order.get("payout_paused"):
        order["payout_paused"] = False
        store.put("orders", order)
    group = len(ctx.members())
    if rule == "majority":
        if order.get("payout_paused"):
            return [ctx.reply("Thank you, your approval is noted. The payout is paused until the leader "
                              "reviews a question.")]
        need, leader_in = needed(group), ctx.leader_id() in votes
        members_in = len(votes - {ctx.leader_id()})  # the leader's vote is separate from the member majority
        if members_in >= need and not leader_in:
            return [ctx.reply(f"Thank you. All {need} member approvals in; waiting for the leader.")]
        if members_in < need:
            tail = "the leader has approved" if leader_in else "the leader's approval is also needed"
            return [ctx.reply(f"Thank you. {members_in} of {need} members have approved; {tail}.")]
    return _pay(ctx, order, sorted(votes), rule)


def _pay(ctx, order, voters, rule):
    store = ctx.store
    rate = labour_per_piece(order)
    acc = accepted_map(store, order)
    sh = shares(acc, rate, order.get("payout_overrides"))
    total = sum(sh.values())
    ctx.log("payout_approved", order["order_id"], {"shares": sh, "total": total, "rule": rule, "approved_by": voters}, ctx.mid)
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
    order.update(status="paid", awaiting=None, awaiting_since=None, payout_paused=False)
    store.put("orders", order)
    out.append(msg(ctx.leader_id(), f"Payout approved by {len(voters)} members: {fmt_inr(total)} to {len(sh)} members."
                   f" Group fund {fmt_inr(fund)} ({pieces} × {fmt_inr(order['margin_per_piece'])} margin);"
                   f" overhead reserved {fmt_inr(reserve)} ({pieces} × {fmt_inr(order['overhead_per_piece'])}).", speak=True))
    return out


def _query(ctx, order):
    if order["status"] != "delivered":
        return [ctx.reply("There is no payout waiting for approval.")]
    order["payout_paused"] = True
    ctx.store.put("orders", order)
    ctx.log("payout_query", order["order_id"], {"note": "member asked a question"}, ctx.mid)
    oid = order["order_id"]
    return [ctx.reply("Your leader has been told. The payout is paused until she reviews it.", speak=True),
            msg(ctx.leader_id(), f"{ctx.member['name']} has a question about the payout for {oid}. It is paused."
                f" Talk to her, then tap Approve to resume or Change to adjust.", speak=True,
                buttons=[("Approve", f"approve_payout:{oid}"), ("Change", f"change_payout:{oid}")])]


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
