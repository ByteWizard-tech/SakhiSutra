"""Spoken numbers are confirmed before anything is stored (APP_FLOW "Voice confirmation").

A kind="voice" event whose parse carries a number Core would store (progress pieces; a leader's new order
quantity/deadline) is parked in voice_pending and answered "You said ..., right?" with Yes/No buttons
(confirm_voice / reject_voice). Yes replays the parsed intent with the ORIGINAL event (and ts); No stores nothing.
One open pending per member (a new one replaces it); it expires after PENDING_REPLY_TIMEOUT_MIN, like Change replies.
"""
from datetime import datetime, timedelta

from core import config
from core.agents.common import Ctx, active_assignment
from shared.contract import InboundEvent

ASK_AGAIN = "Please say or type the number again."


def question(ctx, parsed) -> str | None:
    """The confirmation text, or None when this voice message stores no number (handled as today)."""
    f = parsed["fields"]
    if parsed["intent"] == "progress_update" and f.get("pieces") is not None:
        order, _ = active_assignment(ctx.store, ctx.member)
        return order and f"You said {f['pieces']} {order['product']} finished, right?"
    if parsed["intent"] == "new_order" and ctx.is_leader and f.get("quantity") and f.get("deadline_days"):
        return f"You said a new order of {f['quantity']} {f.get('product') or 'pieces'} in {f['deadline_days']} days, right?"
    return None


def ask(ctx, parsed, text):
    for old in ctx.store.find("voice_pending", member_id=ctx.mid, status="open"):
        ctx.store.put("voice_pending", {**old, "status": "replaced"})
    pid = f"vp_{ctx.store.next_id('vp')}"
    ctx.store.put("voice_pending", {"pending_id": pid, "member_id": ctx.mid, "group_id": ctx.ev.group_id,
                                    "intent": parsed["intent"], "fields": parsed["fields"],
                                    "event": ctx.ev.model_dump(mode="json"), "status": "open",
                                    "created_at": ctx.ev.ts.isoformat()})
    return [ctx.reply(text, speak=True, buttons=[("Yes", f"confirm_voice:{pid}"), ("No", f"reject_voice:{pid}")])]


def answer(ctx, action, pid, intent_agents):
    p = ctx.store.get("voice_pending", pid)
    if not p or p["member_id"] != ctx.mid or p["group_id"] != ctx.ev.group_id:
        return [ctx.reply("That item was not found.")]
    if p["status"] != "open":
        return [ctx.reply(ASK_AGAIN if p["status"] in ("replaced", "expired") else "Already answered.")]
    if ctx.ev.ts - datetime.fromisoformat(p["created_at"]) > timedelta(minutes=config.PENDING_REPLY_TIMEOUT_MIN):
        ctx.store.put("voice_pending", {**p, "status": "expired"})
        return [ctx.reply("That was too long ago. " + ASK_AGAIN, speak=True)]
    if action == "reject_voice":
        ctx.store.put("voice_pending", {**p, "status": "rejected"})
        return [ctx.reply(ASK_AGAIN, speak=True)]
    ctx.store.put("voice_pending", {**p, "status": "confirmed"})
    orig = Ctx(ctx.store, InboundEvent(**p["event"]), ctx.member)
    return intent_agents[p["intent"]].handle(orig, p["intent"], None, p["fields"])
