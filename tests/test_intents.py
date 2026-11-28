from core import intents


def test_rules_new_order():
    assert intents.parse_rules("500 cotton kurtas, delivery in 20 days") == {
        "intent": "new_order", "fields": {"quantity": 500, "product": "cotton kurtas", "deadline_days": 20}}


def test_rules_progress_and_delay():
    assert intents.parse_rules("I finished 10 kurtas today")["fields"] == {"delayed": False, "pieces": 10}
    assert intents.parse_rules("I am delayed, my child is sick")["fields"]["delayed"] is True


def test_rules_account():
    assert intents.parse_rules("How much have I earned?")["intent"] == "account_query"
    assert intents.parse_rules("How many pieces have I submitted?")["intent"] == "account_query"


def test_rules_unknown():
    assert intents.parse_rules("hello")["intent"] == "unknown"


def test_llm_bad_output_falls_back(monkeypatch):
    monkeypatch.setattr(intents.llm, "complete", lambda p, **kw: '{"intent": "new_order", "fields": {"quantity": -5}}')
    assert intents.parse_intent("500 cotton kurtas, delivery in 20 days")["fields"]["quantity"] == 500


def test_llm_good_output_used(monkeypatch):
    monkeypatch.setattr(intents.llm, "complete",
        lambda p, **kw: '```json\n{"intent": "progress_update", "fields": {"pieces": 7, "delayed": false}}\n```')
    assert intents.parse_intent("naanu 7 mugiside")["fields"]["pieces"] == 7
