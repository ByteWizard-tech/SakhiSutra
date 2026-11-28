"""Public Core API for Channel (signatures documented in shared/contract.py:CoreAPI)."""


def handle_event(event, store=None):
    from core.orchestrator import handle_event as f
    return f(event, store)


def register_member(telegram_user_id, join_code, store=None):
    from core.identity import register_member as f
    return f(telegram_user_id, join_code, store)


def member_for_telegram(telegram_user_id, store=None):
    from core.identity import member_for_telegram as f
    return f(telegram_user_id, store)


def run_daily_check(group_id="g_sakhi_01", as_of=None, store=None):
    from core.daily_check import run_daily_check as f
    return f(group_id, as_of, store)


def telegram_for_member(member_id, store=None):
    from core.identity import telegram_for_member as f
    return f(member_id, store)


def member_lang(member_id, store=None):
    from core.identity import member_lang as f
    return f(member_id, store)


def set_member_lang(member_id, lang, store=None):
    from core.identity import set_member_lang as f
    return f(member_id, lang, store)
