import httpx

from channel import bot
from channel.photos import Photos
from channel.tests.test_bot import LAKSHMI, SAVITHA, join, message, tap
from channel.tests.test_voice import VoiceTG

URL = "https://proj.supabase.co"


def photos(handler):
    seen = []

    def record(req):
        seen.append(req)
        return handler(req)

    return Photos(URL, "sb_secret_x", "photos", httpx.Client(transport=httpx.MockTransport(record))), seen


def test_no_keys_never_calls_network():
    p, seen = photos(lambda r: httpx.Response(500))
    p.key = ""
    assert not p.enabled and p.upload(b"jpg", "a.jpg") is None and seen == []


def test_upload_returns_public_url():
    p, seen = photos(lambda r: httpx.Response(200, json={"Key": "photos/members/m_1/a.jpg"}))
    assert p.upload(b"jpg", "members/m_1/a b.jpg") == f"{URL}/storage/v1/object/public/photos/members/m_1/a_b.jpg"
    req = seen[0]
    assert req.url.path == "/storage/v1/object/photos/members/m_1/a_b.jpg" and req.content == b"jpg"
    assert req.headers["authorization"] == "Bearer sb_secret_x" and req.headers["x-upsert"] == "true"


def test_upload_error_returns_none():
    p, _ = photos(lambda r: httpx.Response(403, text="nope"))
    assert p.upload(b"jpg", "a.jpg") is None


class FakePhotos:
    enabled = True

    def __init__(self, url=f"{URL}/storage/v1/object/public/photos/x.jpg"):
        self.url, self.uploads = url, []

    def upload(self, data, path):
        self.uploads.append(path)
        return self.url


def _order(tg):
    join(tg, SAVITHA, "m_savitha")
    join(tg, LAKSHMI, "m_lakshmi")
    for u in (message(SAVITHA, "500 cotton kurtas, delivery in 20 days"), tap(SAVITHA, "approve_quote:o_1"),
              tap(SAVITHA, "approve_split:o_1")):
        bot.handle_update(tg, u)


def test_photo_is_uploaded_largest_size_and_url_reaches_core(monkeypatch):
    seen = []
    tg = VoiceTG()
    _order(tg)
    fake = FakePhotos()
    monkeypatch.setattr(bot, "photos", fake)
    monkeypatch.setattr(bot.core, "handle_event", lambda ev: seen.append(ev) or [])
    sizes = [{"file_id": "small", "file_unique_id": "s", "file_size": 10},
             {"file_id": "big", "file_unique_id": "b", "file_size": 999}]
    bot.handle_update(tg, message(LAKSHMI, caption="my kurta", photo=sizes))
    [ev] = seen
    assert ev.kind == "photo" and ev.photo_url == fake.url and ev.text == "my kurta"
    assert tg.downloads[-1] == "big" and fake.uploads[0].startswith("members/m_lakshmi/")
    assert bot.CHECKING_PHOTO in tg.to(LAKSHMI)[-1][1]
    assert "api.telegram.org" not in ev.photo_url


def test_failed_upload_still_goes_to_leader_review(monkeypatch):
    tg = VoiceTG()
    _order(tg)
    monkeypatch.setattr(bot, "photos", FakePhotos(url=None))
    bot.handle_update(tg, message(LAKSHMI, caption="my kurta", photo=[{"file_id": "p", "file_unique_id": "p"}]))
    assert ("Approve", "approve_photo:f_1") in tg.to(SAVITHA)[-1][2]
    assert not any(bot.CHECKING_PHOTO in t for _, t, _ in tg.to(LAKSHMI))
