"""Leader replies after a Change tap (orders.awaiting): timeout, cancel, other intents, which-order."""
import re
from datetime import datetime, timedelta

from core import config
from core.agents.common import Ctx
from core.intents import parse_rules


def live(ctx):
    """Orders waiting for a leader reply after a Change tap; expired ones are cleared."""
    live = []
    for o in ctx.store.find("orders", group_id=ctx.ev.group_id):
        if not o.get("awaiting"):
            continue
        since = datetime.fromisoformat(o["awaiting_since"]) if o.get("awaiting_since") else ctx.ev.ts
        if ctx.ev.ts - since > timedelta(minutes=config.PENDING_REPLY_TIMEOUT_MIN):
            o.update(awaiting=None, awaiting_since=None)
            ctx.store.put("orders", o)
        else:
            live.append(o)
    return live


def reply(ctx, pending, intent_agents, reply_agents):
    words = f"{ctx.ev.text} {ctx.ev.original_text}".lower()
    if any(w in words.split() or w in words for w in config.CANCEL_WORDS):
        for o in pending:
            o.update(awaiting=None, awaiting_since=None)
            ctx.store.put("orders", o)
        return [ctx.reply("Cancelled. Nothing was changed.")]
    # "clearly another intent" is judged by the deterministic rules, so a reply like "Lakshmi 30" is never
    # mistaken for progress by the LLM; the pending change is kept.
    other = parse_rules(ctx.ev.text)
    if other["intent"] in intent_agents:
        return intent_agents[other["intent"]].handle(ctx, other["intent"], None, other["fields"])
    order = pending[0] if len(pending) == 1 else None
    if order is None:
        m = re.match(r"\s*(o_\d+)\b[\s,:-]*(.*)", ctx.ev.text, re.S)
        order = m and next((o for o in pending if o["order_id"] == m.group(1)), None)
        if not order:
            which = " or ".join(f"{o['order_id']} ({o['awaiting']})" for o in pending)
            return [ctx.reply(f"Which order? Start your reply with the order number: {which}. Or say cancel.")]
        ctx = Ctx(ctx.store, ctx.ev.model_copy(update={"text": m.group(2)}), ctx.member)
    return reply_agents[order["awaiting"]].handle(ctx, "reply", order)
