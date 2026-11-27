"""Split agent: pieces proportional to capacity x working days; exact sum; leader overrides fixed."""


def allocate(quantity: int, members: list[dict], working_days: int,
             fixed: dict[str, int] | None = None) -> dict[str, int]:
    fixed = dict(fixed or {})
    if sum(fixed.values()) > quantity:
        raise ValueError("fixed pieces exceed order quantity")
    rest = [m for m in members if m["member_id"] not in fixed]
    left = quantity - sum(fixed.values())
    if not rest:
        if left:
            raise ValueError("no members left to take remaining pieces")
        return fixed
    weights = {m["member_id"]: m["capacity_per_day"] * max(working_days, 1) for m in rest}
    total = sum(weights.values())
    shares = {mid: left * w // total for mid, w in weights.items()}
    # remainder: one piece each, highest capacity first, ties by member_id
    order = sorted(rest, key=lambda m: (-m["capacity_per_day"], m["member_id"]))
    for i in range(left - sum(shares.values())):
        shares[order[i % len(order)]["member_id"]] += 1
    shares.update(fixed)
    assert sum(shares.values()) == quantity
    return shares


def capacity_note(quantity: int, members: list[dict], working_days: int) -> str:
    cap = sum(m["capacity_per_day"] for m in members) * working_days
    if cap < quantity:
        return f" Not enough capacity: short by {quantity - cap} pieces. Consider a longer deadline."
    if cap < quantity * 1.1:
        return f" Group capacity is {cap} in {working_days} days; tight."
    return ""
