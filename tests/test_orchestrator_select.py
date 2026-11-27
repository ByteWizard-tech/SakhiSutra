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


def test_lyzr_stub_does_not_fake_calls(monkeypatch):
    monkeypatch.setattr(config, "ORCHESTRATOR", "lyzr")
    monkeypatch.setattr(config, "LYZR_API_KEY", "test-key")
    o = orchestrator.make_orchestrator()
    assert isinstance(o, orchestrator.LyzrOrchestrator)
    with pytest.raises(NotImplementedError):
        o.understand("500 kurtas in 20 days")


def test_unknown_orchestrator(monkeypatch):
    monkeypatch.setattr(config, "ORCHESTRATOR", "magic")
    with pytest.raises(ValueError):
        orchestrator.make_orchestrator()


def test_maths_independent_of_orchestrator():
    assert breakdown(500)["fair"] == 300  # agents own the maths; orchestrators never compute
