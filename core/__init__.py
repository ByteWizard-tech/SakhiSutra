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
