import pytest
from pydantic import ValidationError

from shared.contract import InboundEvent, OutboundMessage, parse_button


def test_event_round_trip():
    e = InboundEvent(member_id="m_lakshmi", group_id="g_sakhi_01", kind="voice",
                     text="500 cotton kurtas, delivery in 20 days", lang="kn",
                     ts="2026-12-03T10:12:00+05:30")
    assert InboundEvent.model_validate_json(e.model_dump_json()) == e


def test_naive_ts_rejected():
    with pytest.raises(ValidationError):
        InboundEvent(member_id="m_x", group_id="g_x", kind="text", lang="kn", ts="2026-12-03T10:12:00")


def test_outbound_buttons():
    m = OutboundMessage.model_validate({"to_member_id": "m_savitha", "text": "ok",
        "buttons": [{"label": "Approve", "value": "approve_payout:o_17"}]})
    assert parse_button(m.buttons[0].value) == ("approve_payout", "o_17")


def test_bad_button():
    with pytest.raises(ValueError):
        parse_button("delete_all:o_1")


def test_lang_required():
    with pytest.raises(ValidationError, match="lang"):
        InboundEvent(member_id="m_x", group_id="g_x", kind="text", ts="2026-12-03T10:12:00+05:30")


def test_text_defaults_kept():
    e = InboundEvent(member_id="m_x", group_id="g_x", kind="button", lang="hi",
                     button_value="approve_quote:o_1", ts="2026-12-03T10:12:00+05:30")
    assert e.text == "" and e.original_text == ""
