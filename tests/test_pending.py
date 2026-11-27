import pytest

from tests.helpers import ev, say, tap
from core.orchestrator import handle_event
from core.store import MemoryStore


def at(s, text, minute):
    return handle_event(ev("m_savitha", text=text).model_copy(
        update={"ts": ev("m_savitha").ts.replace(minute=minute)}), s)


def _change_quote():
    s = MemoryStore()
    say(s, "m_savitha", "500 cotton kurtas, delivery in 20 days")
    tap(s, "change_quote:o_1")  # at 10:00
    return s


def test_reply_within_timeout():
    s = _change_quote()
    [r] = at(s, "280", 20)
    assert "₹280" in r.text


def test_timeout_clears_pending():
    s = _change_quote()
    at(s, "hello", 31)  # 31 minutes later
    assert s.get("orders", "o_1")["awaiting"] is None
    assert s.get("orders", "o_1")["quoted_price_per_piece"] == 300


@pytest.mark.parametrize("word", ["cancel", "ರದ್ದು", "रद्द"])
def test_cancel_words(word):
    s = _change_quote()
    [r] = say(s, "m_savitha", word)
    assert r.text == "Cancelled. Nothing was changed."
    assert s.get("orders", "o_1")["awaiting"] is None


def test_cancel_in_original_text():
    s = _change_quote()
    e = ev("m_savitha", text="cancel it").model_copy(update={"text": "stop", "original_text": "ರದ್ದು"})
    [r] = handle_event(e, s)
    assert r.text.startswith("Cancelled")


def test_other_intent_handled_and_pending_kept():
    s = _change_quote()
    out = say(s, "m_savitha", "How much have I earned?")
    assert "no tasks yet" in out[0].text
    assert s.get("orders", "o_1")["awaiting"] == "price"
    [r] = say(s, "m_savitha", "280")
    assert "₹280" in r.text


def test_two_pending_asks_which():
    s = _change_quote()
    say(s, "m_savitha", "100 bags in 10 days")      # rules: a new order is "clearly another intent"
    tap(s, "change_quote:o_2")
    [r] = say(s, "m_savitha", "250")
    assert "Which order?" in r.text and "o_1 (price)" in r.text and "o_2 (price)" in r.text
    [r] = say(s, "m_savitha", "o_2 250")
    assert "₹250" in r.text
    assert s.get("orders", "o_2")["quoted_price_per_piece"] == 250
    assert s.get("orders", "o_1")["quoted_price_per_piece"] == 300
