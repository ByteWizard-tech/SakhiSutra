"""Track agent: progress vs expected rate; proposes reallocation. Thresholds are config PLACEHOLDERs."""
from datetime import date

from core import config
from core.agents import pay
from core.agents.common import active_assignment, dates, msg, reported


def expected(assigned: int, elapsed_days: int, working_days: int) -> int:
    return min(assigned, assigned * max(elapsed_days, 0) // max(working_days, 1))


def is_behind(reported: int, assigned: int, elapsed_days: int, working_days: int,
              said_delayed: bool = False) -> bool:
    if reported >= assigned:
        return False
    return said_delayed or reported < config.TRACK_BEHIND_RATIO * expected(assigned, elapsed_days, working_days)


def pieces_to_move(reported: int, assigned: int, capacity: int, days_left: int) -> int:
    """What she cannot finish at full capacity; at least MIN_REALLOCATION_PIECES when she is behind."""
    return max(config.MIN_REALLOCATION_PIECES, assigned - reported - capacity * max(days_left, 0))


def spare(capacity: int, days_left: int, assigned: int, reported: int) -> int:
    return capacity * max(days_left, 0) - max(assigned - reported, 0)


def pick_helper(candidates: list[dict], move: int) -> dict | None:
    """candidates: [{member_id, name, spare}]; largest spare that can take the pieces, ties by member_id."""
    ok = [c for c in candidates if c["spare"] >= move]
    return min(ok, key=lambda c: (-c["spare"], c["member_id"])) if ok else None


# ---------- workflow ----------

def handle(ctx, action, target=None, fields=None):
    """progress_update (fields) | accept_reallocation / reject_reallocation (target=reallocation)."""
    return {"progress_update": _progress, "accept_reallocation": _accept,
            "reject_reallocation": _reject}[action](ctx, target, fields or {})


def _progress(ctx, _, f):
    order, a = active_assignment(ctx.store, ctx.member)
    if not order:
        return [ctx.reply("You have no open task right now.")]
    done = reported(ctx.store, order["order_id"], ctx.mid)
    if "pieces" not in f:
        return _delay_note(ctx, order, a, done, f) if f.get("delayed") else [
            ctx.reply("How many pieces have you finished?", speak=True)]
    add = min(f.get("pieces", 0), max(a["pieces"] - done, 0))
    if add:
        ctx.store.put("progress", {"progress_id": f"p_{ctx.store.next_id('p')}", "order_id": order["order_id"], "member_id": ctx.mid,
                                   "pieces": add, "ts": ctx.ev.ts.isoformat(),
                                   "source": ctx.ev.kind if ctx.ev.kind != "button" else "text"})
        ctx.log("units_produced", a["assignment_id"], {"pieces": add}, ctx.mid)
        done += add
        if order["status"] == "split_approved":
            order["status"] = "in_production"
            ctx.store.put("orders", order)
    clamped = f" (counted {add}; your task is {a['pieces']})" if add < f.get("pieces", 0) else ""
    out = [ctx.reply(f"Noted{clamped}. You have done {done} of {a['pieces']} {order['product']}.", speak=True)]
    out += check_member(ctx, order, ctx.member, a, done, f.get("delayed", False))
    return out + pay.maybe_deliver(ctx, order)


def _delay_note(ctx, order, a, done, f):
    """A delay with no number: note it, tell the leader, counts unchanged."""
    note = (ctx.ev.text or "delayed").strip()[:200]
    ctx.store.put("progress", {"progress_id": f"p_{ctx.store.next_id('p')}", "order_id": order["order_id"],
                               "member_id": ctx.mid, "pieces": 0, "ts": ctx.ev.ts.isoformat(),
                               "source": ctx.ev.kind if ctx.ev.kind in ("text", "voice") else "text",
                               "note": note})
    ctx.log("delay_reported", a["assignment_id"], {"note": note, "done": done}, ctx.mid)
    out = [ctx.reply("Noted. I have told your leader about the delay.", speak=True),
           msg(ctx.leader_id(), f"{ctx.member['name']} reported a delay: \"{note}\". "
                                f"Pieces unchanged: {done} of {a['pieces']} done.", speak=True)]
    return out + check_member(ctx, order, ctx.member, a, done, True)


def check_member(ctx, order, member, a, done, delayed, on: date | None = None):
    """Run Track for one member; returns a reallocation proposal for the leader if she is behind."""
    store = ctx.store
    on = on or ctx.ev.ts.date()
    due, days = dates(order)
    elapsed = (on - date.fromisoformat(order["created_at"][:10])).days
    if not is_behind(done, a["pieces"], elapsed, days, delayed):
        return []
    if store.find("reallocations", order_id=order["order_id"], from_member_id=member["member_id"], status="proposed"):
        return []
    days_left = (due - on).days
    move = pieces_to_move(done, a["pieces"], member["capacity_per_day"], days_left)
    cands = []
    for m in ctx.members():
        oa = store.get("assignments", f"a_{order['order_id']}_{m['member_id']}")
        if m["member_id"] == member["member_id"] or not oa:
            continue
        cands.append({"member_id": m["member_id"], "name": m["name"],
                      "spare": spare(m["capacity_per_day"], days_left, oa["pieces"],
                                     reported(store, order["order_id"], m["member_id"]))})
    helper = pick_helper(cands, move)
    exp = expected(a["pieces"], elapsed, days)
    why = "she reported a delay" if delayed else f"{done} of {exp} expected by now"
    leader = ctx.leader_id()
    if not helper:
        return [msg(leader, f"{member['name']} is behind ({why}). No one has {move} pieces of spare capacity.", speak=True)]
    rid = f"r_{store.next_id('r')}"
    store.put("reallocations", {"realloc_id": rid, "order_id": order["order_id"], "from_member_id": member["member_id"],
                                "to_member_id": helper["member_id"], "pieces": move, "status": "proposed"})
    return [msg(leader, f"{member['name']} is behind: {done} done, {why}. Move {move} {order['product']}"
                f" to {helper['name']} (spare capacity {helper['spare']})?", speak=True,
                buttons=[("Accept", f"accept_reallocation:{rid}"), ("Reject", f"reject_reallocation:{rid}")])]


def _accept(ctx, r, _):
    if r["status"] != "proposed":
        return [ctx.reply("Already decided.")]
    store = ctx.store
    order = store.get("orders", r["order_id"])
    fa = store.get("assignments", f"a_{r['order_id']}_{r['from_member_id']}")
    ta = store.get("assignments", f"a_{r['order_id']}_{r['to_member_id']}")
    move = min(r["pieces"], fa["pieces"] - reported(store, r["order_id"], r["from_member_id"]))
    if move <= 0:
        r["status"] = "rejected"
        store.put("reallocations", r)
        return [ctx.reply("Nothing left to move; she has caught up.")]
    fa["pieces"] -= move
    ta["pieces"] += move
    store.put("assignments", fa)
    store.put("assignments", ta)
    r.update(status="accepted", pieces=move)
    store.put("reallocations", r)
    ctx.log("reallocated", r["realloc_id"], {"from": r["from_member_id"], "to": r["to_member_id"], "pieces": move}, ctx.mid)
    fm, tm = store.get("members", r["from_member_id"]), store.get("members", r["to_member_id"])
    p = order["product"]
    return [msg(fm["member_id"], f"{fm['name']}, {move} of your {p} moved to {tm['name']}. Your task is now {fa['pieces']}.", speak=True),
            msg(tm["member_id"], f"{tm['name']}, {move} more {p} for you, from {fm['name']}. Your task is now {ta['pieces']}.", speak=True),
            ctx.reply(f"Done. Moved {move} {p} from {fm['name']} to {tm['name']}.")]


def _reject(ctx, r, _):
    if r["status"] != "proposed":
        return [ctx.reply("Already decided.")]
    r["status"] = "rejected"
    ctx.store.put("reallocations", r)
    return [ctx.reply("OK, no change.")]
