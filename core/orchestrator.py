"""Orchestrator: understand the message, route to one of five agents (+ account). No maths here.

Routing table: docs/AGENTS_ARCHITECTURE.md.
"""
import logging
import threading
from typing import Protocol

from core import config, pending, voice_confirm
from core.agents import account, check, pay, price, split, track
from core.agents.common import Ctx, msg
from core.intents import parse_intent
from core.store import Store, make_store
from shared.contract import InboundEvent, OutboundMessage, parse_button

HELP = "Sorry, I did not understand. You can say: new order, progress, or how much I earned."

INTENT_AGENTS = {"new_order": price, "progress_update": track, "account_query": account}
BUTTON_AGENTS = {"approve_quote": price, "change_quote": price,
                 "approve_split": split, "change_split": split,
                 "accept_reallocation": track, "reject_reallocation": track,
                 "accept_flag": check, "approve_photo": check, "reject_flag": check,
                 "approve_payout": pay, "change_payout": pay, "query_payout": pay}
VOICE_ACTIONS = {"confirm_voice", "reject_voice"}  # core/voice_confirm.py; any member, own pending only
MEMBER_ACTIONS = {"approve_payout", "query_payout"}  # pay agent checks the approval rule
REPLY_AGENTS = {"price": price, "split": split, "payout": pay}  # orders.awaiting -> agent
ENTITY_TABLE = {"o": "orders", "r": "reallocations", "f": "quality_flags"}

_default_store: Store | None = None


def default_store() -> Store:
    """The store handle_event uses when none is passed (shared with core/api.py)."""
    global _default_store
    _default_store = _default_store or make_store()
    return _default_store


class Orchestrator(Protocol):
    def handle(self, event: InboundEvent, store: Store) -> list[OutboundMessage]: ...


class LocalOrchestrator:
    """Plain Python routing. Intent understanding: Gemini when keyed, else offline rules."""

    def understand(self, text: str) -> dict:
        return parse_intent(text)

    def handle(self, event: InboundEvent, store: Store) -> list[OutboundMessage]:
        member = store.get("members", event.member_id)
        if not member or member["group_id"] != event.group_id:
            return [msg(event.member_id, "You are not registered in this group. Please ask your leader.")]
        ctx = Ctx(store, event, member)
        if event.kind == "button":
            return _route_button(ctx)
        if event.kind == "photo":
            return check.handle(ctx, "photo")
        if ctx.is_leader and (live := pending.live(ctx)):
            return pending.reply(ctx, live, INTENT_AGENTS, REPLY_AGENTS)
        parsed = self.understand(event.text)
        if event.kind == "voice" and (ask := voice_confirm.question(ctx, parsed)):
            return voice_confirm.ask(ctx, parsed, ask)
        agent = INTENT_AGENTS.get(parsed["intent"])
        return agent.handle(ctx, parsed["intent"], None, parsed["fields"]) if agent else [ctx.reply(HELP)]


class LyzrOrchestrator(LocalOrchestrator):
    """Lyzr replaces only understand() (intent + fields, which picks the agent). All maths stays in the
    Python agents. Any Lyzr failure or timeout falls back to the local parser (Gemini/rules), logged."""

    def __init__(self):
        if not (config.LYZR_API_KEY and config.LYZR_AGENT_ID):
            raise RuntimeError("ORCHESTRATOR=lyzr needs LYZR_API_KEY and LYZR_AGENT_ID; or use ORCHESTRATOR=local")

    def understand(self, text: str) -> dict:
        from core import lyzr
        if norm := lyzr.parse(text):
            return {**norm, "source": "lyzr"}
        log.warning("Lyzr gave no usable intent; using the local parser")
        return super().understand(text)


def make_orchestrator() -> Orchestrator:
    kind = config.ORCHESTRATOR
    if kind == "local":
        return LocalOrchestrator()
    if kind == "lyzr":
        return LyzrOrchestrator()
    raise ValueError(f"unknown ORCHESTRATOR={kind!r}; use local or lyzr")


_orchestrator: Orchestrator | None = None


_lock = threading.RLock()  # one event at a time per process: IDs and ledger seq stay ordered
log = logging.getLogger("sakhisutra.core")
SORRY = "Sorry, something went wrong. The leader has been told."


def handle_event(event: InboundEvent, store: Store | None = None) -> list[OutboundMessage]:
    """Never raises to Channel: errors are logged and both member and leader are told."""
    global _orchestrator
    with _lock:
        store = store or default_store()
        try:
            _orchestrator = _orchestrator or make_orchestrator()
            with store.transaction():  # SQLite: a failed event leaves no partial rows
                return _orchestrator.handle(event, store)
        except Exception as exc:
            log.exception("handle_event failed: member=%s group=%s kind=%s button=%s ts=%s",
                          event.member_id, event.group_id, event.kind, event.button_value, event.ts.isoformat())
            out = [msg(event.member_id, SORRY)]
            try:
                leader = store.get("groups", event.group_id)["leader_member_id"]
                if leader != event.member_id:
                    out.append(msg(leader, f"Error while handling a {event.kind} message from "
                                           f"{event.member_id}: {type(exc).__name__}. Please check the logs."))
            except Exception:
                log.exception("could not notify leader")
            return out


def _route_button(ctx):
    try:
        action, eid = parse_button(ctx.ev.button_value or "")
    except ValueError:
        return [ctx.reply(HELP)]
    if action in VOICE_ACTIONS:
        return voice_confirm.answer(ctx, action, eid, INTENT_AGENTS)
    if not ctx.is_leader and action not in MEMBER_ACTIONS:
        return [ctx.reply("Only the leader can do this.")]
    row = ctx.store.get(ENTITY_TABLE.get(eid.split("_")[0], "orders"), eid)
    order = row and (row if eid.startswith("o_") else ctx.store.get("orders", row["order_id"]))
    agent = BUTTON_AGENTS.get(action)
    if not order or order["group_id"] != ctx.ev.group_id or not agent:
        return [ctx.reply("That item was not found.")]
    return agent.handle(ctx, action, row)
