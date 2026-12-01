import pytest

from core import config, orchestrator
from core.agents.price import breakdown


def test_default_is_local():
    assert isinstance(orchestrator.make_orchestrator(), orchestrator.LocalOrchestrator)


def test_lyzr_needs_key(monkeypatch):
    monkeypatch.setattr(config, "ORCHESTRATOR", "lyzr")
    monkeypatch.setattr(config, "LYZR_API_KEY", "")
    with pytest.raises(RuntimeError, match="LYZR_API_KEY"):
        orchestrator.make_orchestrator()


def test_lyzr_falls_back_to_local_without_reply(monkeypatch):
    monkeypatch.setattr(config, "ORCHESTRATOR", "lyzr")
    monkeypatch.setattr(config, "LYZR_API_KEY", "test-key")
    monkeypatch.setattr(config, "LYZR_AGENT_ID", "agent-1")
    monkeypatch.setattr(config, "LYZR_API_URL", "https://lyzr.invalid/v3/inference/chat/")
    from core import lyzr
    monkeypatch.setattr(lyzr, "chat", lambda *a, **k: None)
    o = orchestrator.make_orchestrator()
    assert isinstance(o, orchestrator.LyzrOrchestrator)
    assert o.understand("500 kurtas in 20 days")["source"] == "rules"


def test_unknown_orchestrator(monkeypatch):
    monkeypatch.setattr(config, "ORCHESTRATOR", "magic")
    with pytest.raises(ValueError):
        orchestrator.make_orchestrator()


def test_maths_independent_of_orchestrator():
    assert breakdown(500)["fair"] == 300  # agents own the maths; orchestrators never compute
