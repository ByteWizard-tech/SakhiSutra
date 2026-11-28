import logging

import pytest
from google.genai import errors

from core import llm


def _err(code, status, message="x"):
    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {"error": {"code": code, "message": message, "status": status}})


def _fake(monkeypatch, outcomes):
    """outcomes: {model: Exception | str}; records the models called, in order."""
    calls = []

    class Models:
        def generate_content(self, model, contents, **kw):
            calls.append(model)
            out = outcomes[model]
            if isinstance(out, Exception):
                raise out
            return type("R", (), {"text": out})()

    monkeypatch.setattr(llm.config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr(llm.config, "GEMINI_MODELS", ["m1", "m2"])
    monkeypatch.setattr(llm, "_client", lambda: type("C", (), {"models": Models()})())
    return calls


@pytest.mark.parametrize("exc", [_err(429, "RESOURCE_EXHAUSTED"), _err(503, "UNAVAILABLE", "The model is overloaded"),
                                 _err(504, "DEADLINE_EXCEEDED"), TimeoutError("read timed out")])
def test_busy_first_model_falls_back_to_second(monkeypatch, caplog, exc):
    calls = _fake(monkeypatch, {"m1": exc, "m2": "ok"})
    with caplog.at_level(logging.INFO, logger="sakhisutra.llm"):
        assert llm.complete("p") == "ok"
    assert calls == ["m1", "m2"] and llm.last_model == "m2"
    assert "trying m2" in caplog.text and "answered by m2" in caplog.text


def test_first_model_answers(monkeypatch, caplog):
    calls = _fake(monkeypatch, {"m1": "ok", "m2": "unused"})
    with caplog.at_level(logging.INFO, logger="sakhisutra.llm"):
        assert llm.complete("p") == "ok"
    assert calls == ["m1"] and "answered by m1" in caplog.text


def test_both_busy_returns_none(monkeypatch):
    calls = _fake(monkeypatch, {"m1": _err(503, "UNAVAILABLE"), "m2": _err(504, "DEADLINE_EXCEEDED")})
    assert llm.complete("p") is None and calls == ["m1", "m2"] and llm.last_model is None


@pytest.mark.parametrize("exc", [_err(404, "NOT_FOUND"), _err(400, "INVALID_ARGUMENT"), ValueError("bad")])
def test_other_errors_do_not_try_next_model(monkeypatch, exc):
    calls = _fake(monkeypatch, {"m1": exc, "m2": "unused"})
    assert llm.complete("p") is None and calls == ["m1"]


def test_parse_intent_falls_back_to_rules_when_all_models_busy(monkeypatch):
    from core.intents import parse_intent
    _fake(monkeypatch, {"m1": _err(503, "UNAVAILABLE"), "m2": _err(429, "RESOURCE_EXHAUSTED")})
    r = parse_intent("500 kurtas in 3 weeks")
    assert r["source"] == "rules" and r["fields"]["deadline_days"] == 21


def test_default_models_and_timeout():
    import importlib

    from core import config
    importlib.reload(config)
    assert config.GEMINI_MODELS == ["gemini-3.5-flash-lite", "gemini-3.5-flash"] and config.GEMINI_TIMEOUT_S == 10


def test_intent_parsing_uses_temperature_zero(monkeypatch):
    seen = []

    class Models:
        def generate_content(self, model, contents, **kw):
            seen.append(kw.get("config"))
            return type("R", (), {"text": '{"intent": "account_query", "fields": {}}'})()

    monkeypatch.setattr(llm.config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr(llm, "_client", lambda: type("C", (), {"models": Models()})())
    from core.intents import parse_intent
    assert parse_intent("My payment?")["source"] == "gemini"
    assert seen[0] is not None and seen[0].temperature == 0
    llm.complete("free text")  # other callers keep the model default
    assert seen[1] is None
