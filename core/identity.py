"""Telegram identity mapping (Channel's /join <code> flow). Core stores the id; it never imports Telegram."""
from core.agents.common import msg
from core.store import Store
from shared.contract import OutboundMessage


def _store(store):
    from core.orchestrator import default_store
    return store or default_store()


def register_member(telegram_user_id: int, join_code: str, store: Store | None = None) -> OutboundMessage:
    """Link a Telegram user to the member whose join code this is.
    On failure to_member_id is f"tg:{telegram_user_id}" (no member yet); Channel replies to that chat."""
    from core.orchestrator import _lock
    with _lock:
        store = _store(store)
        anon = f"tg:{telegram_user_id}"
        code = str(join_code).strip()
        [member] = store.find("members", join_code=code) or [None]
        if not member:
            return msg(anon, "That code is not right. Please ask your leader for your 4-digit code.")
        already = store.find("members", telegram_user_id=telegram_user_id)
        if already and already[0]["member_id"] != member["member_id"]:
            return msg(anon, f"This phone is already registered as {already[0]['name']}. Please ask your leader.")
        if member["telegram_user_id"] not in (None, telegram_user_id):
            return msg(anon, "This code is already used by another phone. Please ask your leader.")
        if member["telegram_user_id"] == telegram_user_id:
            return msg(member["member_id"], f"You are already registered, {member['name']}.", speak=True)
        member["telegram_user_id"] = telegram_user_id
        store.put("members", member)
        group = store.get("groups", member["group_id"])
        return msg(member["member_id"], f"Welcome {member['name']}! You are registered in {group['name']}.", speak=True)


def member_for_telegram(telegram_user_id: int, store: Store | None = None) -> tuple[str, str] | None:
    """(member_id, group_id) for a registered Telegram user, else None."""
    found = _store(store).find("members", telegram_user_id=telegram_user_id)
    return (found[0]["member_id"], found[0]["group_id"]) if found else None


def telegram_for_member(member_id: str, store: Store | None = None) -> int | None:
    """The member's linked Telegram user id (private chat id), or None if she has not /join-ed."""
    m = _store(store).get("members", member_id)
    return m["telegram_user_id"] if m else None


def member_lang(member_id: str, store: Store | None = None) -> str:
    """The member's language; falls back to her group's, then to DEFAULT_LANG for an unknown member."""
    from core import config
    store = _store(store)
    m = store.get("members", member_id)
    if not m:
        return config.DEFAULT_LANG
    group = store.get("groups", m["group_id"]) or {}
    return m.get("lang") or group.get("lang") or config.DEFAULT_LANG


def set_member_lang(member_id: str, lang: str, store: Store | None = None) -> OutboundMessage:
    """Channel's `/lang hi`. Writes members.lang and a lang_changed ledger row; replies in plain text."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from core import config, ledger
    from core.orchestrator import _lock
    with _lock:
        store = _store(store)
        m = store.get("members", member_id)
        if not m:
            return msg(member_id, "You are not registered in this group. Please ask your leader.")
        code = (lang or "").strip().lower()
        options = ", ".join(f"{c} ({name})" for c, name in config.SUPPORTED_LANGS.items())
        if code not in config.SUPPORTED_LANGS:
            return msg(member_id, f"Sorry, that language is not available. Choose one of: {options}. "
                                  f"For example: /lang hi")
        name = config.SUPPORTED_LANGS[code]
        if m.get("lang") == code:
            return msg(member_id, f"Your language is already {name}.")
        old = m.get("lang")
        with store.transaction():
            m["lang"] = code
            store.put("members", m)
            ledger.record(store, ts=datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(), group_id=m["group_id"],
                          event_type="lang_changed", entity_id=member_id, member_id=member_id,
                          payload={"from": old, "to": code})
        return msg(member_id, f"Done. Your messages will now be in {name}.")
