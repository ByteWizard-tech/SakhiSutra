from core import orchestrator
from core.agents import account, check, pay, price, split, track
from shared.contract import BUTTON_ACTIONS


def test_every_button_action_routes_to_an_agent():
    assert set(orchestrator.BUTTON_AGENTS) | orchestrator.VOICE_ACTIONS == BUTTON_ACTIONS
    assert not set(orchestrator.BUTTON_AGENTS) & orchestrator.VOICE_ACTIONS


def test_five_agents_plus_account_expose_handle():
    for agent in (price, split, track, check, pay, account):
        assert callable(agent.handle)
    routed = set(orchestrator.BUTTON_AGENTS.values()) | set(orchestrator.INTENT_AGENTS.values())
    assert routed == {price, split, track, check, pay, account}


def test_orchestrator_has_no_maths():
    import inspect
    src = inspect.getsource(orchestrator)
    assert "fmt_inr" not in src and "breakdown" not in src and len(src.splitlines()) < 150
