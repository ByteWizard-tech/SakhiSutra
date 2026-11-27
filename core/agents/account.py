"""My account (Mera Hisaab): a member's own record only. The ledger's payout_paid rows are the paid truth."""
from core.money import fmt_inr, short_date


def member_reply(name: str, product: str, submitted: int, accepted: int, rate: int,
                 paid: int | None, paid_on=None) -> str:
    if paid is None:
        return (f"{name}, you submitted {submitted} {product}. "
                f"Earnings are paid after the group approves the payout.")
    return (f"{name}, you submitted {submitted} {product}, {accepted} accepted. "
            f"You earned {fmt_inr(paid)} ({accepted} × {fmt_inr(rate)} labour), approved on {short_date(paid_on)}.")
