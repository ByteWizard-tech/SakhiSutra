import json
import subprocess
import sys

import pytest

from core import intents, llm
from core.intents import parse_rules, words_to_numbers

ORDER = "new_order"
PROG = "progress_update"
ACCT = "account_query"


@pytest.mark.parametrize("text,intent,fields", [
    # requested list
    ("We got an order for 500 kurtas within 20 days", ORDER, {"quantity": 500, "product": "kurtas", "deadline_days": 20}),
    ("500 kurtas in 3 weeks", ORDER, {"quantity": 500, "product": "kurtas", "deadline_days": 21}),
    ("I completed ten kurtas", PROG, {"delayed": False, "pieces": 10}),
    ("how much money did I get", ACCT, {}),
    ("my payment", ACCT, {}),
    ("My payment?", ACCT, {}),
    ("My machine broke", PROG, {"delayed": True}),
    ("I am sick today", PROG, {"delayed": True}),
    ("I can't work tomorrow", PROG, {"delayed": True}),
    ("I can’t work tomorrow", PROG, {"delayed": True}),
    ("I will be late", PROG, {"delayed": True}),
    ("There is a problem with thread", PROG, {"delayed": True}),
    # status report §8.1
    ("I made 10 but my machine broke", PROG, {"delayed": True, "pieces": 10}),
    # number words one to hundred
    ("I finished twenty-five kurtas", PROG, {"delayed": False, "pieces": 25}),
    ("I finished ninety nine kurtas", PROG, {"delayed": False, "pieces": 99}),
    ("a hundred bags in two weeks", ORDER, {"quantity": 100, "product": "bags", "deadline_days": 14}),
    # unchanged
    ("500 cotton kurtas, delivery in 20 days", ORDER, {"quantity": 500, "product": "cotton kurtas", "deadline_days": 20}),
    ("Order: 300 bags by 15 days", ORDER, {"quantity": 300, "product": "bags", "deadline_days": 15}),
    ("Lakshmi 30", "unknown", {}),
    ("280", "unknown", {}),
])
def test_rules(text, intent, fields):
    assert parse_rules(text) == {"intent": intent, "fields": fields}


def test_words_to_numbers_edges():
    assert words_to_numbers("one two nineteen twenty") == "1 2 19 20"
    assert words_to_numbers("anyone someone") == "anyone someone"
    assert words_to_numbers("one hundred") == "100"


def test_source_reported(monkeypatch):
    monkeypatch.setattr(intents.llm, "complete", lambda p, **kw: None)
    assert intents.parse_intent("my payment")["source"] == "rules"
    monkeypatch.setattr(intents.llm, "complete", lambda p, **kw: '{"intent": "account_query", "fields": {}}')
    assert intents.parse_intent("my payment")["source"] == "gemini"


def test_llm_check_without_key():
    r = subprocess.run([sys.executable, "-m", "core.llm_check"], capture_output=True, text=True,
                       env={"PATH": "", "GEMINI_API_KEY": ""})
    assert r.returncode == 1 and "GEMINI_API_KEY is not set" in r.stdout and "new_order" in r.stdout


class _Resp:
    def __init__(self, content=b"img", ctype="image/jpeg"):
        self.content, self.headers = content, {"content-type": ctype}

    def raise_for_status(self):
        pass


def _mock_gemini(monkeypatch, text):
    calls = []

    class Models:
        def generate_content(self, model, contents, **kw):
            calls.append(contents)
            return type("R", (), {"text": text})()

    monkeypatch.setattr(llm.config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr(llm, "_client", lambda: type("C", (), {"models": Models()})())
    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, timeout: _Resp())
    return calls


def test_judge_photo_mismatch(monkeypatch):
    calls = _mock_gemini(monkeypatch, '```json\n{"match": false, "reason": "Collar stitching is uneven."}\n```')
    assert llm.judge_photo("https://x.test/s.jpg", "https://x.test/r.jpg") == (False, "Collar stitching is uneven.")
    assert calls[0][0] == llm.PHOTO_PROMPT and len(calls[0]) == 3  # prompt, reference, sample


def test_judge_photo_match_and_reason_capped(monkeypatch):
    _mock_gemini(monkeypatch, json.dumps({"match": True, "reason": "x" * 999}))
    ok, reason = llm.judge_photo("s", "r")
    assert ok is True and len(reason) == llm.config.VISION_REASON_MAX_CHARS


def test_judge_photo_bad_json_returns_none(monkeypatch):
    _mock_gemini(monkeypatch, "I think it looks fine")
    assert llm.judge_photo("s", "r") is None


def test_judge_photo_offline():
    assert llm.judge_photo("s", "r") is None


def test_llm_check_phrase_list():
    from core.llm_check import PHRASES
    for p in ("Nanu eshtu sampadisiddini?", "मैंने 15 कुर्ते पूरे किए", "ನಾನು 10 ಕುರ್ತಾ ಮುಗಿಸಿದೆ",
              "Order of 200 bags, need in 2 weeks", "I finished 10 kurtas today"):
        assert PHRASES.count(p) == 1


def test_llm_check_pace(monkeypatch, capsys):
    from core import llm_check
    sleeps = []
    monkeypatch.setattr(llm_check.config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr(llm_check, "parse_intent", lambda p: {"intent": "unknown", "fields": {}, "source": "rules"})
    monkeypatch.setattr(llm_check.time, "sleep", sleeps.append)
    assert llm_check.main(["--pace", "13"]) == 0
    assert sleeps == [13.0] * (len(llm_check.PHRASES) - 1)
    assert "pace 13s" in capsys.readouterr().out
