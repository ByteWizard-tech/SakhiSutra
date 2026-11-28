"""Telegram <-> Core. Run: python -m channel.bot

Every update becomes one InboundEvent for core.handle_event; every OutboundMessage goes to its member's chat.
Offline for now (no Bhashini): text in English, voice notes get "please type", speak=True is sent as text.
"""
import logging
import os
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

import core  # noqa: E402  (after load_dotenv so Core reads the same .env)
from core.orchestrator import default_store  # noqa: E402
from shared.contract import InboundEvent, OutboundMessage  # noqa: E402
from channel.telegram import Telegram  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_LANG = os.getenv("CHANNEL_DEFAULT_LANG") or "kn"
JOIN_HELP = "Welcome to SakhiSutra. Please send /join followed by your 4-digit code, for example: /join 1234"
VOICE_LATER = "Voice notes are not ready yet. Please type your message."
DAILY_CHECK_HOUR = 9  # IST; APP_FLOW "Daily check" suggests 09:00
log = logging.getLogger("sakhisutra.channel")


def _member(member_id: str) -> dict | None:
    # shortcut: reads Core's store for chat id + lang; switch to a CoreAPI telegram_for_member() once agreed with Omesh
    return default_store().get("members", member_id)


def deliver(tg: Telegram, messages: list[OutboundMessage]) -> None:
    for m in messages:
        if m.to_member_id.startswith("tg:"):  # failed /join: reply to that chat
            chat = int(m.to_member_id[3:])
        else:
            chat = (_member(m.to_member_id) or {}).get("telegram_user_id")
        if not chat:
            log.info("not linked, skipped %s: %s", m.to_member_id, m.text)
            continue
        tg.send(chat, m.text, [(b.label, b.value) for b in m.buttons])


def _event(member_id, group_id, ts, **fields) -> InboundEvent:
    lang = (_member(member_id) or {}).get("lang") or DEFAULT_LANG
    return InboundEvent(member_id=member_id, group_id=group_id, lang=lang, ts=ts, **fields)


def handle_update(tg: Telegram, update: dict) -> None:
    if q := update.get("callback_query"):
        tg.answer(q["id"])
        user, ts, msg = q["from"]["id"], datetime.now(IST), None
    elif msg := update.get("message"):
        user, ts = msg["from"]["id"], datetime.fromtimestamp(msg["date"], IST)  # time she sent it, even if we were down
    else:
        return

    text = (msg or {}).get("text") or (msg or {}).get("caption") or ""
    if text.startswith("/join"):
        return deliver(tg, [core.register_member(user, text.removeprefix("/join").strip())])
    found = core.member_for_telegram(user)
    if not found:
        return tg.send(user, JOIN_HELP)
    member_id, group_id = found

    if q:
        ev = _event(member_id, group_id, ts, kind="button", button_value=q.get("data", ""))
    elif "voice" in msg:
        return tg.send(user, VOICE_LATER)
    elif "photo" in msg:
        # shortcut: no upload yet; Core flags a photo without URL for the leader to approve by hand (approve_photo)
        ev = _event(member_id, group_id, ts, kind="photo", text=text)
    elif text.startswith("/start"):
        return tg.send(user, "You are registered. Send a message, for example: How much have I earned?")
    elif text:
        ev = _event(member_id, group_id, ts, kind="text", text=text, original_text=text)
    else:
        return  # stickers, locations, ...
    deliver(tg, core.handle_event(ev))


def daily_check(tg: Telegram, now: datetime, last_run):
    """From DAILY_CHECK_HOUR IST, once per day: Track every group's members (incl. silent ones). Returns the run date."""
    # shortcut: last run kept in memory, so a restart after 09:00 runs it again that day; persist it if that bothers leaders
    if now.hour < DAILY_CHECK_HOUR or last_run == now.date():
        return last_run
    for g in default_store().find("groups"):
        deliver(tg, core.run_daily_check(g["group_id"], now.date()))
    return now.date()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx logs request URLs, which contain the bot token
    token = os.getenv("TELEGRAM_BOT_TOKEN") or sys.exit("Set TELEGRAM_BOT_TOKEN in .env")
    tg = Telegram(token)
    me = tg.call("getMe") or sys.exit("Telegram refused the token (or no network).")
    log.info("running as @%s", me["username"])
    offset, last_check = None, None
    while True:
        try:
            last_check = daily_check(tg, datetime.now(IST), last_check)
        except Exception:
            log.exception("daily check failed")
            last_check = datetime.now(IST).date()  # don't retry every poll
        updates = tg.updates(offset)
        if updates is None:  # network error: wait and poll again
            time.sleep(2)
            continue
        for u in updates:
            offset = u["update_id"] + 1  # acknowledge, so Telegram never resends it
            try:
                handle_update(tg, u)
            except Exception:
                log.exception("update %s failed", u["update_id"])


if __name__ == "__main__":
    main()
