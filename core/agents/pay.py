"""Pay agent: shares from accepted pieces x labour per piece. Margin/overhead not distributed (NOT DECIDED)."""


def labour_per_piece(order: dict) -> int:
    return round(float(order["labour_hours_per_piece"]) * order["hourly_wage"])


def accepted(assigned: int, reported: int, rejected_pieces: int) -> int:
    return max(min(assigned, reported) - rejected_pieces, 0)


def shares(accepted_by_member: dict[str, int], rate: int, overrides: dict[str, int] | None = None) -> dict[str, int]:
    out = {mid: n * rate for mid, n in accepted_by_member.items()}
    out.update(overrides or {})
    return out
