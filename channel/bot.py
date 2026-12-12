"""Telegram <-> Core. Run: python -m channel.bot

Every update becomes one InboundEvent for core.handle_event; every OutboundMessage goes to its member's chat.
Speech via Sarvam AI (channel/sarvam.py). No SARVAM_API_KEY = offline: English text, voice notes get "please type",
speak=True goes out as text only.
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
from channel import numwords, sarvam, spoken  # noqa: E402
from channel.photos import Photos  # noqa: E402
from channel.telegram import Telegram  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_LANG = os.getenv("CHANNEL_DEFAULT_LANG") or "kn"
JOIN_HELP = "Welcome to SakhiSutra. Please send /join followed by your 4-digit code, for example: /join 1234"
VOICE_LATER = "Voice notes are not ready yet. Please type your message."
VOICE_UNCLEAR = "Sorry, I could not hear that clearly. Please send it again, or type your message."
VOICE_TOO_LONG = f"Please keep voice notes under {sarvam.MAX_STT_S} seconds, or send it in two parts."
DAILY_CHECK_HOUR = 9  # IST; APP_FLOW "Daily check" suggests 09:00
log = logging.getLogger("sakhisutra.channel")
speech = sarvam.Sarvam()  # tests replace this with a fake
photos = Photos()  # Supabase Storage; tests replace this too
CHECKING_PHOTO = "Thank you. Checking the photo, please wait a moment."
held: dict[str, list[OutboundMessage]] = {}  # test switch only; shortcut: in memory, lost on restart


def _lang(member_id: str) -> str:
    return DEFAULT_LANG if member_id.startswith("tg:") else core.member_lang(member_id)


def localize(text: str, lang: str) -> tuple[str, bool]:
    """(text for her, safe_to_speak). English fallback when translation fails; English appended when a number
    in the English text is missing from the translation, so a bad translation can never change an amount."""
    if lang == "en" or not text.strip():
        return text, True
    out = speech.translate(text, "en", lang)
    if out is None:
        return text, False
    if not sarvam.numbers_kept(text, out):
        log.warning("translation dropped a number; sending English too")
        return f"{out}\n\n(English) {text}", False
    return out, True


def deliver(tg: Telegram, messages: list[OutboundMessage]) -> None:
    for m in messages:
        if m.to_member_id.startswith("tg:"):  # failed /join: reply to that chat
            chat = int(m.to_member_id[3:])
        else:
            chat = core.telegram_for_member(m.to_member_id)
        if not chat:
            if os.getenv("CHANNEL_TEST_SWITCH") == "1":  # one phone: keep it until /switch to her
                held.setdefault(m.to_member_id, []).append(m)
            log.info("not linked, skipped %s: %s", m.to_member_id, m.text)
            continue
        lang = _lang(m.to_member_id)
        text, speakable = localize(m.text, lang)
        buttons = [(localize(b.label, lang)[0], b.value) for b in m.buttons]  # values never translated
        tg.send(chat, text, buttons)
        if m.speak and lang != "en":
            line = spoken.spoken_version(m.text, [b.value for b in m.buttons])  # short, no sums; the text keeps all
            if line == m.text:
                said, ok = text, speakable
            else:
                said, ok = localize(line, lang)
            audio = speech.tts(numwords.speakable(said, lang), lang) if ok and said else None  # TTS misreads digits
            if audio:
                tg.send_voice(chat, audio)


def _event(member_id, group_id, ts, **fields) -> InboundEvent:
    return InboundEvent(member_id=member_id, group_id=group_id, lang=core.member_lang(member_id), ts=ts, **fields)


def _to_english(text: str, lang: str) -> str:
    """Typed text in her script goes to Core in English; plain ASCII (English or Latin-typed) passes through."""
    if lang == "en" or text.isascii():
        return text
    return speech.translate(text, lang, "en") or text  # Core's parser still sees her words if translation fails


def _voice_event(tg, user, member_id, group_id, ts, voice: dict):
    """OGG -> transcript (her language) -> English. Returns (event, None) or (None, reply for her)."""
    if not speech.enabled:
        return None, VOICE_LATER
    if (voice.get("duration") or 0) > sarvam.MAX_STT_S:
        return None, VOICE_TOO_LONG
    lang = core.member_lang(member_id)
    getattr(tg, "action", lambda *a: None)(user, "typing")
    audio = tg.file_bytes(voice["file_id"])
    said = speech.stt(audio, lang) if audio else None
    if not said:
        return None, VOICE_UNCLEAR
    english = said if lang == "en" else speech.translate(said, lang, "en")
    if not english:
        return None, VOICE_UNCLEAR
    log.info("voice %s: %d chars heard", member_id, len(said))
    return _event(member_id, group_id, ts, kind="voice", text=english, original_text=said), None


def _switch(tg, user: int, arg: str):
    """TEST/DEMO ONLY (CHANNEL_TEST_SWITCH=1): re-link this Telegram account to another member by name or join code,
    so one phone can play leader and worker. Off by default: join codes stay one phone per member."""
    from core.orchestrator import _lock
    store = default_store()
    members = store.find("members")
    arg = arg.strip().lower()
    if not arg:
        names = ", ".join(f"{m['name']} ({'leader' if m['role'] == 'leader' else 'member'})" for m in members)
        return tg.send(user, f"Test mode. Switch with /switch <name or code>. Members: {names}")
    target = next((m for m in members if m["join_code"] == arg or m["name"].lower() == arg
                   or m["member_id"].lower() == arg), None)
    if not target:
        return tg.send(user, "No such member. Send /switch to see the list.")
    with _lock:
        for m in store.find("members", telegram_user_id=user):  # free this account, and the target's old phone
            store.put("members", {**m, "telegram_user_id": None})
        target = store.get("members", target["member_id"])
        store.put("members", {**target, "telegram_user_id": user})
    deliver(tg, [OutboundMessage(to_member_id=target["member_id"],
                                 text=f"Switched. You are now {target['name']} ({target['role']}).")]
            + held.pop(target["member_id"], []))


def _upload_photo(tg, member_id: str, msg: dict) -> str | None:
    """Largest size -> Supabase Storage -> public URL. Never a Telegram file URL (it holds the bot token)."""
    if not photos.enabled or not msg.get("photo"):
        return None
    best = max(msg["photo"], key=lambda p: p.get("file_size") or p.get("width", 0) * p.get("height", 0))
    data = tg.file_bytes(best["file_id"])
    if not data:
        return None
    name = best.get("file_unique_id") or best["file_id"][-16:]
    return photos.upload(data, f"members/{member_id}/{msg.get('date', 0)}_{name}.jpg")


def handle_update(tg: Telegram, update: dict) -> None:
    if q := update.get("callback_query"):
        tg.answer(q["id"])
        user, ts, msg = q["from"]["id"], datetime.now(IST), None
    elif msg := update.get("message"):
        user, ts = msg["from"]["id"], datetime.fromtimestamp(msg["date"], IST)  # time she sent it, even if we were down
    else:
        return

    text = (msg or {}).get("text") or (msg or {}).get("caption") or ""
    if text.startswith("/switch"):
        if os.getenv("CHANNEL_TEST_SWITCH") != "1":
            return tg.send(user, "Switching is not available.")
        return _switch(tg, user, text.removeprefix("/switch"))
    if text.startswith("/join"):
        return deliver(tg, [core.register_member(user, text.removeprefix("/join").strip())])
    found = core.member_for_telegram(user)
    if not found:
        return tg.send(user, JOIN_HELP)
    member_id, group_id = found

    if q:
        ev = _event(member_id, group_id, ts, kind="button", button_value=q.get("data", ""))
    elif "voice" in msg:
        ev, reply = _voice_event(tg, user, member_id, group_id, ts, msg["voice"])
        if reply:
            return deliver(tg, [OutboundMessage(to_member_id=member_id, text=reply)])
    elif "photo" in msg:
        url = _upload_photo(tg, member_id, msg)  # None -> Core sends it to the leader to approve by hand
        if url:
            deliver(tg, [OutboundMessage(to_member_id=member_id, text=CHECKING_PHOTO)])  # vision check takes ~10 s
        ev = _event(member_id, group_id, ts, kind="photo", photo_url=url,
                    text=_to_english(text, core.member_lang(member_id)))
    elif text.startswith("/lang"):
        return deliver(tg, [core.set_member_lang(member_id, text.removeprefix("/lang").strip())])
    elif text.startswith("/start"):
        return deliver(tg, [OutboundMessage(to_member_id=member_id,
                                            text="You are registered. Send a message, for example: How much have I earned?")])
    elif text:
        ev = _event(member_id, group_id, ts, kind="text", original_text=text,
                    text=_to_english(text, core.member_lang(member_id)))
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
    log.info("running as @%s; speech %s", me["username"], "on (Sarvam)" if speech.enabled else "off (no SARVAM_API_KEY)")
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