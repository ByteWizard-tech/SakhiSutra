import pytest

from core.intents import _normalize


def test_missing_fields_is_empty():
    assert _normalize({"intent": "account_query"}) == {"intent": "account_query", "fields": {}}
    assert _normalize({"intent": "unknown", "fields": None}) == {"intent": "unknown", "fields": {}}


@pytest.mark.parametrize("alias", ["quantity", "count", "number"])
def test_progress_alias_maps_to_pieces(alias):
    out = _normalize({"intent": "progress_update", "fields": {alias: 10, "product": "kurtas"}})
    assert out == {"intent": "progress_update", "fields": {"pieces": 10, "product": "kurtas"}}


def test_progress_keeps_pieces_when_present():
    out = _normalize({"intent": "progress_update", "fields": {"quantity": 10, "pieces": 12}})
    assert out["fields"]["pieces"] == 12


def test_new_order_pieces_maps_to_quantity():
    out = _normalize({"intent": "new_order", "fields": {"pieces": 200, "deadline_days": 14, "product": "bags"}})
    assert out == {"intent": "new_order", "fields": {"quantity": 200, "deadline_days": 14, "product": "bags"}}


@pytest.mark.parametrize("bad", [
    {"intent": "progress_update", "fields": {"quantity": -3}},
    {"intent": "progress_update", "fields": {"pieces": "10"}},
    {"intent": "progress_update", "fields": {"count": 2.5}},
    {"intent": "progress_update", "fields": {"pieces": True}},
    {"intent": "new_order", "fields": {"pieces": 200}},           # no deadline
    {"intent": "new_order", "fields": {"quantity": 200, "deadline_days": -1}},
    {"intent": "dance", "fields": {}},
    {"intent": "account_query", "fields": [1]},
    ["not a dict"],
])
def test_still_rejects_bad_numbers_and_shapes(bad):
    assert _normalize(bad) is None


def test_prompt_spells_out_each_schema():
    from core.intents import PROMPT
    p = PROMPT.format(text="500 kurtas in 3 weeks")
    assert "'500 kurtas in 3 weeks'" in p and "JSON object only" in p
    for line in ('{"intent": "new_order", "fields": {"quantity": 500, "deadline_days": 20',
                 '{"intent": "progress_update", "fields": {"pieces": 10, "delayed": true}}',
                 '{"intent": "account_query", "fields": {}}',
                 '{"intent": "unknown", "fields": {}}'):
        assert line in p
