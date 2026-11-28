import pytest

from core import member_lang, set_member_lang
from core.ledger import verify_chain
from core.store import MemoryStore, SQLiteStore


def test_set_lang_writes_member_and_ledger():
    s = MemoryStore()
    r = set_member_lang("m_lakshmi", "hi", s)
    assert r.to_member_id == "m_lakshmi" and r.text == "Done. Your messages will now be in Hindi."
    assert r.buttons == [] and r.speak is False
    assert member_lang("m_lakshmi", s) == "hi"
    row = s.ledger[-1]
    assert row["event_type"] == "lang_changed" and row["payload"] == {"from": "kn", "to": "hi"}
    assert verify_chain(s.ledger) == (True, None)


@pytest.mark.parametrize("code", ["fr", "", "hindi", None])
def test_invalid_code_lists_options(code):
    s = MemoryStore()
    r = set_member_lang("m_lakshmi", code, s)
    assert "kn (Kannada), hi (Hindi), en (English)" in r.text and "/lang hi" in r.text
    assert member_lang("m_lakshmi", s) == "kn" and s.ledger == []


def test_same_lang_and_case():
    s = MemoryStore()
    assert set_member_lang("m_lakshmi", " KN ", s).text == "Your language is already Kannada."
    assert s.ledger == []
    assert set_member_lang("m_lakshmi", "EN", s).text.endswith("English.")


def test_unknown_member():
    assert "not registered" in set_member_lang("m_nobody", "hi", MemoryStore()).text


def test_persists_on_sqlite(tmp_path):
    path = str(tmp_path / "l.db")
    set_member_lang("m_rekha", "en", SQLiteStore(path))
    s2 = SQLiteStore(path)
    assert member_lang("m_rekha", s2) == "en" and s2.ledger_rows()[-1]["event_type"] == "lang_changed"
