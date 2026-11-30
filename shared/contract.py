"""Binding Core <-> Channel interface. Change only with both people's agreement.

ID prefixes: g_ group, m_ member, o_ order, a_ assignment, p_ progress,
f_ quality flag, r_ reallocation proposal. Ledger rows use integer seq.
Button values: "<action>:<entity_id>" (actions in docs/APP_FLOW.md §3).
"""
from typing import Literal, Protocol

from pydantic import AwareDatetime, BaseModel

BUTTON_ACTIONS = {
    "approve_quote", "change_quote", "approve_split", "change_split",
    "accept_reallocation", "reject_reallocation", "accept_flag", "reject_flag",
    "approve_photo", "approve_payout", "change_payout", "query_payout",
    "confirm_voice", "reject_voice",  # added 30 Nov 2026: Yes/No on a spoken number (entity: vp_<n>)
}


class InboundEvent(BaseModel):
    member_id: str
    group_id: str
    kind: Literal["text", "voice", "photo", "button"]
    text: str = ""
    original_text: str = ""
    lang: str  # required: Channel must say which language (e.g. "kn", "hi"); no silent default
    photo_url: str | None = None
    button_value: str | None = None
    ts: AwareDatetime


class Button(BaseModel):
    label: str
    value: str


class OutboundMessage(BaseModel):
    to_member_id: str
    text: str
    speak: bool = False
    buttons: list[Button] = []


def parse_button(value: str) -> tuple[str, str]:
    action, _, entity_id = value.partition(":")
    if action not in BUTTON_ACTIONS or not entity_id:
        raise ValueError(f"bad button value: {value!r}")
    return action, entity_id


class CoreAPI(Protocol):
    """What Core exports to Channel: `from core import handle_event, register_member, member_for_telegram`."""

    def handle_event(self, event: InboundEvent) -> list[OutboundMessage]:
        """Every incoming message. Never raises; errors come back as a friendly reply."""

    def register_member(self, telegram_user_id: int, join_code: str) -> OutboundMessage:
        """Channel's `/join 1234`. Success: to_member_id is the member. Failure (wrong code, code used by
        another phone, phone already linked to someone else): to_member_id is f"tg:{telegram_user_id}"."""

    def member_for_telegram(self, telegram_user_id: int) -> tuple[str, str] | None:
        """(member_id, group_id) for a registered Telegram user, else None (ask them to /join)."""

    def telegram_for_member(self, member_id: str) -> int | None:
        """The member's Telegram user id (= private chat id) to send to, or None if she has not joined."""

    def member_lang(self, member_id: str) -> str:
        """Language code for this member's messages ("kn", "hi", "en"); falls back to her group's language."""

    def set_member_lang(self, member_id: str, lang: str) -> OutboundMessage:
        """Channel's `/lang hi`. Allowed codes: core.config.SUPPORTED_LANGS (kn, hi, en). Writes the member's language
        and a `lang_changed` ledger row; the reply confirms in plain text, or lists the options for a bad code."""
