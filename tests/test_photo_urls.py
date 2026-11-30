import importlib

import pytest

from core import config, seed
from core.agents.check import BAD_PHOTO_URL
from core.photos import photo_url_ok
from tests.helpers import approved_order
from tests.test_reference_photo import photo

TG = "https://api.telegram.org/file/bot123:ABC/photos/file_1.jpg"
SUPA = "https://abc.supabase.co/storage/v1/object/public/photos/ref.jpg"


@pytest.mark.parametrize("url,ok", [(SUPA, True), (TG, False), ("http://abc.supabase.co/x.jpg", False),
                                    ("https://API.Telegram.org/file/x", False), ("", False), (None, False),
                                    ("ftp://x/y.jpg", False), ("https:///nohost", False)])
def test_photo_url_ok(url, ok):
    assert photo_url_ok(url) is ok


@pytest.mark.parametrize("caption", ["", "reference"])
def test_telegram_url_rejected_friendly_nothing_stored(caption):
    s = approved_order()
    n = len(s.ledger)
    [r] = photo(s, "m_savitha" if caption else "m_lakshmi", TG, caption)
    assert r.text == BAD_PHOTO_URL and "bot123" not in r.text
    assert len(s.ledger) == n and s.get("groups", "g_sakhi_01")["reference_photo_url"] is None


@pytest.mark.parametrize("url,expect", [(SUPA, SUPA), (TG, None), ("http://x.test/r.jpg", None)])
def test_reference_from_env_validated(monkeypatch, url, expect):
    monkeypatch.setattr(config, "REFERENCE_PHOTO_URL", url)
    assert importlib.reload(seed).GROUP["reference_photo_url"] == expect
    monkeypatch.setattr(config, "REFERENCE_PHOTO_URL", "")
    importlib.reload(seed)


def test_photo_without_url_still_goes_to_leader():
    s = approved_order()
    out = photo(s, "m_lakshmi", None)
    assert "group will look" in out[0].text and out[1].buttons[0].value == "approve_photo:f_1"
