"""parse_intent with mocked Gemini replies, including the exact bad replies seen live on 28 Nov 2026."""
import pytest

from core import intents
from core.orchestrator import handle_event
from tests.helpers import approved_order, ev


def _reply(monkeypatch, raw):
    monkeypatch.setattr(intents.llm, "complete", lambda p, **kw: raw)


@pytest.mark.parametrize("raw", [
    '{"intent": "account_query"}',                       # seen live: no "fields"
    '```json\n{"intent": "account_query"}\n```',          # seen live: fenced, no "fields"
])
def test_account_query_without_fields(monkeypatch, raw):
    _reply(monkeypatch, raw)
    assert intents.parse_intent("Nanu eshtu sampadisiddini?") == {
        "intent": "account_query", "fields": {}, "source": "gemini"}


@pytest.mark.parametrize("raw,pieces", [
    ('{"intent": "progress_update", "fields": {"product": "kurtas", "quantity": 10}}', 10),   # seen live
    ('{"intent": "progress_update", "fields": {"count": 15}}', 15),
    ('{"intent": "progress_update", "fields": {"number": 3, "delayed": true}}', 3),
    ('```json\n{"intent": "progress_update", "fields": {"quantity": 10, "pieces": 10}}\n```', 10),  # seen live
])
def test_progress_count_aliases(monkeypatch, raw, pieces):
    _reply(monkeypatch, raw)
    r = intents.parse_intent("मैंने 15 कुर्ते पूरे किए")
    assert r["source"] == "gemini" and r["intent"] == "progress_update" and r["fields"]["pieces"] == pieces
    assert not {"quantity", "count", "number"} & r["fields"].keys() or r["fields"].get("quantity") == pieces


def test_new_order_pieces_to_quantity(monkeypatch):
    _reply(monkeypatch, '{"intent": "new_order", "fields": {"pieces": 200, "deadline_days": 14, "product": "bags"}}')
    assert intents.parse_intent("Order of 200 bags, need in 2 weeks")["fields"] == {
        "quantity": 200, "deadline_days": 14, "product": "bags"}


@pytest.mark.parametrize("raw", [
    '{"intent": "progress_update", "fields": {"quantity": -10}}',
    '{"intent": "progress_update", "fields": {"pieces": "ten"}}',
    '{"intent": "new_order", "fields": {"pieces": 200}}',
    'Sure! Here is the JSON you asked for.',
])
def test_bad_replies_fall_back_to_rules(monkeypatch, raw):
    _reply(monkeypatch, raw)
    r = intents.parse_intent("I finished 10 kurtas today")
    assert r == {"intent": "progress_update", "fields": {"delayed": False, "pieces": 10}, "source": "rules"}


def test_quantity_reply_now_counts_pieces_end_to_end(monkeypatch):
    """Before the fix Core replied 'How many pieces have you finished?' for this reply."""
    s = approved_order()  # set up with the rules first, then Gemini answers the member's message
    _reply(monkeypatch, '{"intent": "progress_update", "fields": {"product": "kurtas", "quantity": 10}}')
    [r] = handle_event(ev("m_lakshmi", text="I finished 10 kurtas today", day=5), s)
    assert r.text == "Noted. You have done 10 of 40 cotton kurtas."
