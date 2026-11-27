"""Formatting for spoken/written numbers (docs/FRONTEND_GUIDELINES.md)."""
from datetime import date


def fmt_inr(amount: int) -> str:
    """Indian digit grouping, no decimals: 150000 -> '₹1,50,000'."""
    sign, s = ("-" if amount < 0 else ""), str(abs(int(amount)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join([head] + groups + [tail])
    return f"{sign}₹{s}"


def spoken_day(d: date) -> str:
    """'the 15th' for members."""
    n = d.day
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"the {n}{suffix}"


def short_date(d: date) -> str:
    """'15 Dec' for the leader."""
    return f"{d.day} {d.strftime('%b')}"
