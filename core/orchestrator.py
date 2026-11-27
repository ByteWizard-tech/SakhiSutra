"""Orchestrator: dispatch only (docs/APP_FLOW.md §1). Maths lives in agents/."""
import re
from datetime import date, timedelta

from core import config, ledger
from core.agents import account, check, pay, price, split, track
from core.intents import parse_intent
from core.money import fmt_inr, short_date, spoken_day
from core.store import Store, make_store
from shared.contract import Button, InboundEvent, OutboundMessage, parse_button

_default_store: Store | None = None


def default_store() -> Store:
    """The store handle_event uses when none is passed (shared with core/api.py)."""
    global _default_store
    _default_store = _default_store or make_store()
    return _default_store

HELP = "Sorry, I did not understand. You can say: new order, progress, or how much I earned."


def handle_event(event: InboundEvent, store: Store | None = None) -> list[OutboundMessage]:
    store = store or default_store()
    member = store.get("members", event.member_id)
    if not member or member["group_id"] != event.group_id:
        return [_msg(event.member_id, "You are not registered in this group. Please ask your leader.")]
    ctx = (store, event, member)
    if event.kind == "button":
        return _on_button(*ctx)
    if event.kind == "photo":
        return _on_photo(*ctx)
    if _is_leader(member) and (pending := _awaiting(store, event.group_id)):
        return pending(*ctx)
    parsed = parse_intent(event.text)
    handler = {"new_order": _new_order, "progress_update": _on_progress,
               "account_query": _on_account}.get(parsed["intent"])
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
        if o.get("awaiting") == "payout":
            return lambda s, e, m: _override_payout(s, e, m, o)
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

ENTITY_TABLE = {"o": "orders", "r": "reallocations", "f": "quality_flags"}


def _on_button(store, ev, member):
    try:
        action, eid = parse_button(ev.button_value or "")
    except ValueError:
        return [_msg(member["member_id"], HELP)]
    if not _is_leader(member):
        return [_msg(member["member_id"], "Only the leader can do this.")]
    row = store.get(ENTITY_TABLE.get(eid.split("_")[0], "orders"), eid)
    order = row and (row if eid.startswith("o_") else store.get("orders", row["order_id"]))
    handler = BUTTONS.get(action)
    if not order or order["group_id"] != ev.group_id or not handler:
        return [_msg(member["member_id"], "That item was not found.")]
    return handler(store, ev, member, row)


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


# ---------- progress + track ----------

ACTIVE = ("split_approved", "in_production")


def _active_assignment(store, member):
    orders = [o for o in store.find("orders", group_id=member["group_id"]) if o["status"] in ACTIVE]
    for o in sorted(orders, key=lambda o: o["created_at"], reverse=True):
        a = store.get("assignments", f"a_{o['order_id']}_{member['member_id']}")
        if a and a["pieces"]:
            return o, a
    return None, None


def _reported(store, order_id, member_id):
    return sum(p["pieces"] for p in store.find("progress", order_id=order_id, member_id=member_id))


def _rejected(store, order_id, member_id):
    return sum(f["pieces"] for f in store.find("quality_flags", order_id=order_id, member_id=member_id,
                                               status="rejected_by_group"))


def _on_progress(store, ev, member, f):
    mid = member["member_id"]
    order, a = _active_assignment(store, member)
    if not order:
        return [_msg(mid, "You have no open task right now.")]
    done = _reported(store, order["order_id"], mid)
    add = min(f.get("pieces", 0), max(a["pieces"] - done, 0))
    out = []
    if add:
        n = len(store.find("progress")) + 1
        store.put("progress", {"progress_id": f"p_{n}", "order_id": order["order_id"], "member_id": mid,
                               "pieces": add, "ts": ev.ts.isoformat(), "source": ev.kind if ev.kind != "button" else "text"})
        _log(store, ev, "units_produced", a["assignment_id"], {"pieces": add}, mid)
        done += add
        if order["status"] == "split_approved":
            order["status"] = "in_production"
            store.put("orders", order)
    clamped = f" (counted {add}; your task is {a['pieces']})" if add < f.get("pieces", 0) else ""
    out.append(_msg(mid, f"Noted{clamped}. You have done {done} of {a['pieces']} {order['product']}.", speak=True))
    out += _track(store, ev, order, member, a, done, f.get("delayed", False))
    out += _maybe_deliver(store, ev, order)
    return out


def _track(store, ev, order, member, a, done, delayed):
    due, days = _dates(order)
    elapsed = (ev.ts.date() - date.fromisoformat(order["created_at"][:10])).days
    if not track.is_behind(done, a["pieces"], elapsed, days, delayed):
        return []
    if store.find("reallocations", order_id=order["order_id"], from_member_id=member["member_id"], status="proposed"):
        return []
    days_left = (due - ev.ts.date()).days
    move = track.pieces_to_move(done, a["pieces"], member["capacity_per_day"], days_left)
    cands = []
    for m in _members(store, ev.group_id):
        oa = store.get("assignments", f"a_{order['order_id']}_{m['member_id']}")
        if m["member_id"] == member["member_id"] or not oa:
            continue
        cands.append({"member_id": m["member_id"], "name": m["name"],
                      "spare": track.spare(m["capacity_per_day"], days_left, oa["pieces"],
                                           _reported(store, order["order_id"], m["member_id"]))})
    helper = track.pick_helper(cands, move)
    exp = track.expected(a["pieces"], elapsed, days)
    why = "she reported a delay" if delayed else f"{done} of {exp} expected by now"
    leader = store.get("groups", ev.group_id)["leader_member_id"]
    if not helper:
        return [_msg(leader, f"{member['name']} is behind ({why}). No one has {move} pieces of spare capacity.")]
    rid = f"r_{len(store.find('reallocations')) + 1}"
    store.put("reallocations", {"realloc_id": rid, "order_id": order["order_id"], "from_member_id": member["member_id"],
                                "to_member_id": helper["member_id"], "pieces": move, "status": "proposed"})
    return [_msg(leader, f"{member['name']} is behind: {done} done, {why}. Move {move} {order['product']}"
                 f" to {helper['name']} (spare capacity {helper['spare']})?",
                 buttons=[("Accept", f"accept_reallocation:{rid}"), ("Reject", f"reject_reallocation:{rid}")])]


def _accept_reallocation(store, ev, member, r):
    if r["status"] != "proposed":
        return [_msg(member["member_id"], "Already decided.")]
    order = store.get("orders", r["order_id"])
    fa = store.get("assignments", f"a_{r['order_id']}_{r['from_member_id']}")
    ta = store.get("assignments", f"a_{r['order_id']}_{r['to_member_id']}")
    move = min(r["pieces"], fa["pieces"] - _reported(store, r["order_id"], r["from_member_id"]))
    if move <= 0:
        r["status"] = "rejected"
        store.put("reallocations", r)
        return [_msg(member["member_id"], "Nothing left to move; she has caught up.")]
    fa["pieces"] -= move
    ta["pieces"] += move
    store.put("assignments", fa)
    store.put("assignments", ta)
    r.update(status="accepted", pieces=move)
    store.put("reallocations", r)
    _log(store, ev, "reallocated", r["realloc_id"],
         {"from": r["from_member_id"], "to": r["to_member_id"], "pieces": move}, member["member_id"])
    fm, tm = store.get("members", r["from_member_id"]), store.get("members", r["to_member_id"])
    p = order["product"]
    return [_msg(fm["member_id"], f"{fm['name']}, {move} of your {p} moved to {tm['name']}. Your task is now {fa['pieces']}.", speak=True),
            _msg(tm["member_id"], f"{tm['name']}, {move} more {p} for you, from {fm['name']}. Your task is now {ta['pieces']}.", speak=True),
            _msg(member["member_id"], f"Done. Moved {move} {p} from {fm['name']} to {tm['name']}.")]


def _reject_reallocation(store, ev, member, r):
    if r["status"] != "proposed":
        return [_msg(member["member_id"], "Already decided.")]
    r["status"] = "rejected"
    store.put("reallocations", r)
    return [_msg(member["member_id"], "OK, no change.")]


# ---------- check ----------

def _on_photo(store, ev, member):
    mid = member["member_id"]
    order, a = _active_assignment(store, member)
    if not order:
        return [_msg(mid, "Photo received. You have no open task right now.")]
    ok, reason = check.judge(ev.photo_url, store.get("groups", ev.group_id).get("reference_photo_url"))
    if ok:
        return [_msg(mid, "Looks good, it matches the reference piece.", speak=True)]
    fid = f"f_{len(store.find('quality_flags')) + 1}"
    pieces = _reported(store, order["order_id"], mid)
    store.put("quality_flags", {"flag_id": fid, "order_id": order["order_id"], "member_id": mid,
                                "photo_url": ev.photo_url, "reason": reason, "pieces": pieces,
                                "status": "open", "ts": ev.ts.isoformat()})
    _log(store, ev, "flag_raised", fid, {"reason": reason, "pieces": pieces}, mid)
    first = ("Approve", f"approve_photo:{fid}") if reason == check.UNAVAILABLE else ("Accept", f"accept_flag:{fid}")
    leader = store.get("groups", ev.group_id)["leader_member_id"]
    return [_msg(mid, "Photo received. The group will look at it.", speak=True),
            _msg(leader, f"Check for {member['name']} ({pieces} {order['product']}): {reason} The group decides.",
                 buttons=[first, ("Reject", f"reject_flag:{fid}")])]


def _resolve_flag(status):
    def handler(store, ev, member, flag):
        if flag["status"] != "open":
            return [_msg(member["member_id"], "Already decided.")]
        flag["status"] = status
        store.put("quality_flags", flag)
        _log(store, ev, "flag_resolved", flag["flag_id"], {"status": status, "pieces": flag["pieces"]},
             flag["member_id"])
        m = store.get("members", flag["member_id"])
        word = "accepted" if status == "accepted" else f"not accepted by the group; {flag['pieces']} pieces will not be paid"
        out = [_msg(member["member_id"], f"{m['name']}'s sample {word}.")]
        if status != "accepted":
            out.append(_msg(m["member_id"], f"{m['name']}, the group did not accept your last sample. "
                            "Please talk to your leader.", speak=True))
        return out + _maybe_deliver(store, ev, store.get("orders", flag["order_id"]))
    return handler


# ---------- delivery + pay ----------

def _accepted_map(store, order):
    return {a["member_id"]: pay.accepted(a["pieces"], _reported(store, order["order_id"], a["member_id"]),
                                         _rejected(store, order["order_id"], a["member_id"]))
            for a in store.find("assignments", order_id=order["order_id"]) if a["pieces"]}


def _maybe_deliver(store, ev, order):
    """All pieces reported and no open flags -> delivered, propose payout."""
    if order["status"] not in ACTIVE:
        return []
    assigns = [a for a in store.find("assignments", order_id=order["order_id"]) if a["pieces"]]
    if sum(min(a["pieces"], _reported(store, order["order_id"], a["member_id"])) for a in assigns) < order["quantity"]:
        return []
    if store.find("quality_flags", order_id=order["order_id"], status="open"):
        return []
    order.update(status="delivered", delivered_at=ev.ts.date().isoformat())
    store.put("orders", order)
    acc = _accepted_map(store, order)
    for mid, n in acc.items():
        _log(store, ev, "units_accepted", f"a_{order['order_id']}_{mid}", {"pieces": n}, mid)
    on_time = order["delivered_at"] <= order["deadline"]
    _log(store, ev, "delivered", order["order_id"], {"delivered_at": order["delivered_at"], "on_time": on_time})
    return _propose_payout(store, ev, order)


def _propose_payout(store, ev, order):
    rate = pay.labour_per_piece(order)
    acc = _accepted_map(store, order)
    sh = pay.shares(acc, rate, order.get("payout_overrides"))
    total = sum(sh.values())
    _log(store, ev, "payout_proposed", order["order_id"], {"shares": sh, "rate": rate, "total": total})
    names = {m["member_id"]: m["name"] for m in _members(store, order["group_id"])}
    lines = "\n".join(f"{names[mid]}: {acc[mid]} × {fmt_inr(rate)} = {fmt_inr(v)}"
                      + (" (set by leader)" if mid in (order.get("payout_overrides") or {}) else "")
                      for mid, v in sh.items())
    leader = store.get("groups", order["group_id"])["leader_member_id"]
    oid = order["order_id"]
    return [_msg(leader, f"All {order['quantity']} {order['product']} delivered. Proposed payout: accepted pieces"
                 f" × {fmt_inr(rate)} labour each. Total {fmt_inr(total)}.\n{lines}",
                 buttons=[("Approve", f"approve_payout:{oid}"), ("Change", f"change_payout:{oid}")])]


def _approve_payout(store, ev, member, order):
    mid = member["member_id"]
    if order["status"] == "paid":
        return [_msg(mid, "Already approved.")]
    if order["status"] != "delivered":
        return [_msg(mid, "The order is not delivered yet.")]
    if config.APPROVAL_RULE != "leader":
        raise NotImplementedError("only APPROVAL_RULE=leader is built")  # majority: NOT DECIDED
    if n := len(store.find("quality_flags", order_id=order["order_id"], status="open")):
        return [_msg(mid, f"Resolve {n} open quality flags first.")]
    rate = pay.labour_per_piece(order)
    acc = _accepted_map(store, order)
    sh = pay.shares(acc, rate, order.get("payout_overrides"))
    total = sum(sh.values())
    _log(store, ev, "payout_approved", order["order_id"], {"shares": sh, "total": total, "rule": config.APPROVAL_RULE}, mid)
    out = []
    for m_id, amount in sh.items():  # the only place payout_paid is written
        _log(store, ev, "payout_paid", f"a_{order['order_id']}_{m_id}",
             {"amount": amount, "accepted": acc[m_id], "rate": rate}, m_id)
        m = store.get("members", m_id)
        out.append(_msg(m_id, f"{m['name']}, your payment of {fmt_inr(amount)} is approved"
                        f" ({acc[m_id]} {order['product']} × {fmt_inr(rate)}).", speak=True))
    order.update(status="paid", awaiting=None)
    store.put("orders", order)
    out.append(_msg(mid, f"Payout approved: {fmt_inr(total)} to {len(sh)} members."))
    return out


def _change_payout(store, ev, member, order):
    if order["status"] != "delivered":
        return [_msg(member["member_id"], "The payout can only be changed before it is approved.")]
    order["awaiting"] = "payout"
    store.put("orders", order)
    return [_msg(member["member_id"], "Whose payment should change? Say the name and amount, for example: Lakshmi 3500.")]


def _override_payout(store, ev, member, order):
    m = re.match(r"\s*([A-Za-z]+)\D*(\d+)", ev.text)
    target = m and next((x for x in _members(store, ev.group_id) if x["name"].lower() == m.group(1).lower()), None)
    if not target or f"a_{order['order_id']}_{target['member_id']}" not in {
            a["assignment_id"] for a in store.find("assignments", order_id=order["order_id"]) if a["pieces"]}:
        return [_msg(member["member_id"], "Please say the name and amount, for example: Lakshmi 3500.")]
    order["payout_overrides"] = {**(order.get("payout_overrides") or {}), target["member_id"]: int(m.group(2))}
    order["awaiting"] = None
    store.put("orders", order)
    return _propose_payout(store, ev, order)


# ---------- my account ----------

def _on_account(store, ev, member, f):
    mid = member["member_id"]
    order, a = None, None
    for o in sorted(store.find("orders", group_id=ev.group_id), key=lambda o: o["created_at"], reverse=True):
        a = store.get("assignments", f"a_{o['order_id']}_{mid}")
        if a and a["pieces"]:
            order = o
            break
    if not order:
        return [_msg(mid, f"{member['name']}, you have no tasks yet.", speak=True)]
    # privacy: only this member's rows are read below
    paid_rows = [r for r in store.ledger if r["event_type"] == "payout_paid" and r["member_id"] == mid
                 and r["entity_id"] == a["assignment_id"]]
    submitted = _reported(store, order["order_id"], mid)
    rate = pay.labour_per_piece(order)
    if paid_rows:
        r = paid_rows[-1]
        text = account.member_reply(member["name"], order["product"], submitted, r["payload"]["accepted"],
                                    r["payload"]["rate"], r["payload"]["amount"], date.fromisoformat(r["ts"][:10]))
    else:
        text = account.member_reply(member["name"], order["product"], submitted, 0, rate, None)
    out = [_msg(mid, text, speak=True)]
    if _is_leader(member):
        paid = sum(r["payload"]["amount"] for r in store.ledger
                   if r["event_type"] == "payout_paid" and r["entity_id"].startswith(f"a_{order['order_id']}_"))
        done = sum(p["pieces"] for p in store.find("progress", order_id=order["order_id"]))
        out.append(_msg(mid, f"Group view, {order['order_id']}: {done} of {order['quantity']} {order['product']} done,"
                        f" {fmt_inr(paid)} paid so far."))
    return out


BUTTONS = {"approve_quote": _approve_quote, "change_quote": _change_quote,
           "approve_split": _approve_split, "change_split": _change_split,
           "accept_reallocation": _accept_reallocation, "reject_reallocation": _reject_reallocation,
           "accept_flag": _resolve_flag("accepted"), "approve_photo": _resolve_flag("accepted"),
           "reject_flag": _resolve_flag("rejected_by_group"),
           "approve_payout": _approve_payout, "change_payout": _change_payout}
