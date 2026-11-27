
from core.ledger import append, verify_chain


def _chain(n=4):
    rows = []
    for i in range(n):
        append(rows, ts=f"2026-12-0{i+1}T10:00:00+05:30", group_id="g_sakhi_01",
               event_type="units_produced", entity_id="o_1", member_id="m_lakshmi",
               payload={"pieces": 10})
    return rows


def test_valid_chain():
    assert verify_chain(_chain()) == (True, None)
    assert verify_chain([]) == (True, None)


def test_edit_breaks_chain():
    rows = _chain()
    rows[1]["payload"]["pieces"] = 99
    assert verify_chain(rows) == (False, 2)


def test_delete_breaks_chain():
    rows = _chain()
    del rows[1]
    assert verify_chain(rows)[0] is False


def test_rehash_one_row_still_detected():
    from core.ledger import row_hash
    rows = _chain()
    rows[1]["payload"]["pieces"] = 99
    rows[1]["hash"] = row_hash(rows[1], rows[1]["prev_hash"])
    assert verify_chain(rows) == (False, 3)
