"""My account (Mera Hisaab): a member's own record only. The ledger's payout_paid rows are the paid truth."""
from datetime import date

from core.agents import pay
from core.agents.common import reported
from core.money import fmt_inr, short_date


def member_reply(name: str, product: str, submitted: int, accepted: int, rate: int,
                 paid: int | None, paid_on=None) -> str:
    if paid is None:
        return (f"{name}, you submitted {submitted} {product}. "
                f"Earnings are paid after the group approves the payout.")
    return (f"{name}, you submitted {submitted} {product}, {accepted} accepted. "
            f"You earned {fmt_inr(paid)} ({accepted} × {fmt_inr(rate)} labour), approved on {short_date(paid_on)}.")


# ---------- workflow ----------

def handle(ctx, action="account_query", target=None, fields=None):
    store, mid = ctx.store, ctx.mid
    order, a = None, None
    for o in sorted(store.find("orders", group_id=ctx.ev.group_id), key=lambda o: o["created_at"], reverse=True):
        a = store.get("assignments", f"a_{o['order_id']}_{mid}")
        if a and a["pieces"]:
            order = o
            break
    if not order:
        return [ctx.reply(f"{ctx.member['name']}, you have no tasks yet.", speak=True)]
    # privacy: only this member's rows are read below
    mine = [r for r in store.ledger_rows() if r["event_type"] == "payout_paid" and r["member_id"] == mid]
    paid_rows = [r for r in mine if r["entity_id"] == a["assignment_id"]]
    submitted = reported(store, order["order_id"], mid)
    if paid_rows:
        r = paid_rows[-1]
        text = member_reply(ctx.member["name"], order["product"], submitted, r["payload"]["accepted"],
                            r["payload"]["rate"], r["payload"]["amount"], date.fromisoformat(r["ts"][:10]))
    else:
        text = member_reply(ctx.member["name"], order["product"], submitted, 0, pay.labour_per_piece(order), None)
    if mine:
        n = len({r["entity_id"] for r in mine})
        text += f" All orders so far: {fmt_inr(sum(r['payload']['amount'] for r in mine))} from {n} order{'s' * (n > 1)}."
    out = [ctx.reply(text, speak=True)]
    if ctx.is_leader:
        paid = sum(r["payload"]["amount"] for r in store.ledger_rows()
                   if r["event_type"] == "payout_paid" and r["entity_id"].startswith(f"a_{order['order_id']}_"))
        done = sum(p["pieces"] for p in store.find("progress", order_id=order["order_id"]))
        fund = pay.fund_totals(store.ledger_rows(), order["order_id"])
        out.append(ctx.reply(f"Group view, {order['order_id']}: {done} of {order['quantity']} {order['product']} done,"
                             f" {fmt_inr(paid)} paid so far. Group fund {fmt_inr(fund['group_fund'])},"
                             f" overhead reserved {fmt_inr(fund['overhead_reserved'])}.", speak=True))
    return out
