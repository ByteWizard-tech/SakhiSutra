"""Track agent: progress vs expected rate; proposes reallocation. Thresholds are config PLACEHOLDERs."""
from core import config


def expected(assigned: int, elapsed_days: int, working_days: int) -> int:
    return min(assigned, assigned * max(elapsed_days, 0) // max(working_days, 1))


def is_behind(reported: int, assigned: int, elapsed_days: int, working_days: int,
              said_delayed: bool = False) -> bool:
    if reported >= assigned:
        return False
    return said_delayed or reported < config.TRACK_BEHIND_RATIO * expected(assigned, elapsed_days, working_days)


def pieces_to_move(reported: int, assigned: int, capacity: int, days_left: int) -> int:
    """What she cannot finish at full capacity; at least 1 when she is behind."""
    return max(1, assigned - reported - capacity * max(days_left, 0))


def spare(capacity: int, days_left: int, assigned: int, reported: int) -> int:
    return capacity * max(days_left, 0) - max(assigned - reported, 0)


def pick_helper(candidates: list[dict], move: int) -> dict | None:
    """candidates: [{member_id, name, spare}]; largest spare that can take the pieces, ties by member_id."""
    ok = [c for c in candidates if c["spare"] >= move]
    return min(ok, key=lambda c: (-c["spare"], c["member_id"])) if ok else None
