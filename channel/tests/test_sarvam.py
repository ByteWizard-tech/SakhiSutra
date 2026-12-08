import base64
import json

import httpx

from channel import sarvam
from channel.sarvam import Sarvam

OGG = b"OggS" + b"\0" * 20


def client(handler, tmp_path, key="KEY"):
    seen = []

    def record(req):
        seen.append(req)
        return handler(req)

    return Sarvam(key, httpx.Client(transport=httpx.MockTransport(record)), tmp_path), seen


def test_no_key_never_calls_network(tmp_path):
    s, seen = client(lambda r: httpx.Response(500), tmp_path, key="")
    assert not s.enabled
    assert s.stt(OGG, "kn") is None and s.translate("hi", "en", "kn") is None and s.tts("hi", "kn") is None
    assert seen == []


def test_stt_sends_ogg_multipart_with_kannada(tmp_path):
    s, seen = client(lambda r: httpx.Response(200, json={"transcript": " ಇಂದು 10 ಕುರ್ತಾ ", "language_code": "kn-IN"}),
                     tmp_path)
    assert s.stt(OGG, "kn") == "ಇಂದು 10 ಕುರ್ತಾ"
    req = seen[0]
    assert req.url.path == "/speech-to-text" and req.headers["api-subscription-key"] == "KEY"
    body = req.content
    assert b'name="model"\r\n\r\nsaaras:v4' in body and b'name="language_code"\r\n\r\nkn-IN' in body
    assert b'name="mode"\r\n\r\ntranscribe' in body and OGG in body


def test_errors_return_none(tmp_path):
    s, _ = client(lambda r: httpx.Response(429, text="quota"), tmp_path)
    assert s.stt(OGG, "kn") is None and s.translate("hi", "en", "kn") is None and s.tts("hi", "kn") is None

    def boom(r):
        raise httpx.ConnectTimeout("slow")
    s, _ = client(boom, tmp_path)
    assert s.translate("hi", "en", "kn") is None


def test_translate_body_and_disk_cache(tmp_path):
    s, seen = client(lambda r: httpx.Response(200, json={"translated_text": "ನಮಸ್ಕಾರ"}), tmp_path)
    assert s.translate("Hello", "en", "kn") == "ನಮಸ್ಕಾರ"
    body = json.loads(seen[0].content)
    assert body["source_language_code"] == "en-IN" and body["target_language_code"] == "kn-IN"
    assert body["model"] == "mayura:v1" and body["numerals_format"] == "international"
    # a fresh client (bot restart) reads the cache: no second paid call
    s2, seen2 = client(lambda r: httpx.Response(500), tmp_path)
    assert s2.translate("Hello", "en", "kn") == "ನಮಸ್ಕಾರ" and seen2 == []


def test_translate_long_text_is_chunked_by_line(tmp_path):
    s, seen = client(lambda r: httpx.Response(200, json={"translated_text": "T"}), tmp_path)
    text = "\n".join(["x" * 500] * 4)
    assert s.translate(text, "en", "kn") == "T\nT\nT\nT"
    assert all(len(json.loads(r.content)["input"]) <= sarvam.CHUNK for r in seen)


def test_same_language_is_free(tmp_path):
    s, seen = client(lambda r: httpx.Response(500), tmp_path)
    assert s.translate("Hello", "en", "en") == "Hello" and seen == []


def test_tts_returns_ogg_and_caches(tmp_path):
    reply = {"audios": [base64.b64encode(OGG).decode()]}
    s, seen = client(lambda r: httpx.Response(200, json=reply), tmp_path)
    assert s.tts("ನಮಸ್ಕಾರ", "kn") == OGG
    body = json.loads(seen[0].content)
    assert body["output_audio_codec"] == "opus" and body["speech_sample_rate"] == 48000
    assert body["language_code"] == "kn-IN" and body["model"] == "bulbul:v3"
    assert s.tts("ನಮಸ್ಕಾರ", "kn") == OGG and len(seen) == 1


def test_tts_too_long_is_skipped(tmp_path):
    s, seen = client(lambda r: httpx.Response(500), tmp_path)
    assert s.tts("x" * (sarvam.MAX_TTS_CHARS + 1), "kn") is None and seen == []


def test_number_guard():
    assert sarvam.numbers("₹3,600 (40 × ₹90) on 15 Dec") == {"3600", "40", "90", "15"}
    assert sarvam.numbers_kept("You earned ₹3,600 (40 × ₹90).", "ನೀವು ₹3600 ಗಳಿಸಿದ್ದೀರಿ (40 × ₹90).")
    assert not sarvam.numbers_kept("You earned ₹3,600.", "ನೀವು ₹360 ಗಳಿಸಿದ್ದೀರಿ.")


def test_out_of_credits_stops_calls_but_cache_still_works(tmp_path):
    ok, _ = client(lambda r: httpx.Response(200, json={"translated_text": "ನಮಸ್ಕಾರ"}), tmp_path)
    ok.translate("Hello", "en", "kn")  # cached while credits lasted
    s, seen = client(lambda r: httpx.Response(402, text="Insufficient credits"), tmp_path)
    assert s.translate("New line", "en", "kn") is None and s.exhausted and not s.enabled
    assert s.stt(OGG, "kn") is None and s.tts("hi", "kn") is None and len(seen) == 1  # no more paid calls
    assert s.translate("Hello", "en", "kn") == "ನಮಸ್ಕಾರ"


def test_plain_rate_limit_is_not_out_of_credits(tmp_path):
    s, _ = client(lambda r: httpx.Response(429, text="Too many requests"), tmp_path)
    s.translate("Hello", "en", "kn")
    assert not s.exhausted


def test_unfaithful_translation_is_retried_once_then_dropped_and_never_cached(tmp_path):
    replies = iter(["10 rupees", "10 rupees", "ನೀವು 10 kurtas"])
    s, seen = client(lambda r: httpx.Response(200, json={"translated_text": next(replies)}), tmp_path)
    assert s.translate("You said 10 kurtas finished", "en", "kn") is None and len(seen) == 2
    assert s.translate("You said 10 kurtas finished", "en", "kn") == "ನೀವು 10 kurtas"  # not poisoned
