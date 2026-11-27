import pytest

from core.agents.split import allocate, capacity_note
from core.seed import MEMBERS


def test_demo_split():
    s = allocate(500, MEMBERS, 12)
    assert s["m_lakshmi"] == 40
    assert s["m_savitha"] == 60 and s["m_bhagya"] == 20
    assert sum(s.values()) == 500


@pytest.mark.parametrize("q", [1, 7, 499, 501, 537, 1000])
def test_always_exact_sum(q):
    assert sum(allocate(q, MEMBERS, 12).values()) == q


def test_remainder_goes_to_highest_capacity():
    s = allocate(501, MEMBERS, 12)
    assert s["m_kavya"] == 61 and s["m_savitha"] == 60  # tie on capacity 6 -> member_id order


def test_override_rebalances_rest():
    s = allocate(500, MEMBERS, 12, fixed={"m_lakshmi": 30})
    assert s["m_lakshmi"] == 30 and sum(s.values()) == 500


def test_override_too_big():
    with pytest.raises(ValueError):
        allocate(10, MEMBERS, 12, fixed={"m_lakshmi": 11})


def test_capacity_note():
    assert capacity_note(500, MEMBERS, 12) == ""          # 600 capacity
    assert "short by 100" in capacity_note(700, MEMBERS, 12)


def test_tight_factor_from_config(monkeypatch):
    from core import config
    assert capacity_note(560, MEMBERS, 12).endswith("tight.")  # 600 < 560 * 1.1
    monkeypatch.setattr(config, "CAPACITY_TIGHT_FACTOR", 1.0)
    assert capacity_note(560, MEMBERS, 12) == ""


def test_min_reallocation_from_config(monkeypatch):
    from core import config
    from core.agents.track import pieces_to_move
    assert pieces_to_move(30, 40, 4, 6) == 1
    monkeypatch.setattr(config, "MIN_REALLOCATION_PIECES", 5)
    assert pieces_to_move(30, 40, 4, 6) == 5
