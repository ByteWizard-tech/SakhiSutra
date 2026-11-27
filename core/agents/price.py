"""Price agent: cost breakdown in plain Python; text is a template (numbers never from the LLM)."""
from core import config
from core.money import fmt_inr


def breakdown(quantity: int, *, material=None, labour_hours=None, hourly_wage=None,
              overhead=None, margin=None, guess=None) -> dict:
    material = config.MATERIAL_PER_PIECE if material is None else material
    labour_hours = config.LABOUR_HOURS_PER_PIECE if labour_hours is None else labour_hours
    hourly_wage = config.HOURLY_WAGE if hourly_wage is None else hourly_wage
    overhead = config.OVERHEAD_PER_PIECE if overhead is None else overhead
    margin = config.MARGIN_PER_PIECE if margin is None else margin
    guess = config.GUESS_PRICE_PER_PIECE if guess is None else guess
    labour = round(labour_hours * hourly_wage)
    fair = material + labour + overhead + margin
    return {"quantity": quantity, "material": material, "labour_hours": labour_hours,
            "hourly_wage": hourly_wage, "labour": labour, "overhead": overhead,
            "margin": margin, "fair": fair, "minimum": fair - margin,
            "quote_total": fair * quantity, "guess": guess,
            "uplift": (fair - guess) * quantity}


def explain(b: dict, product: str) -> str:
    hours = f"{b['labour_hours']:g}"
    text = (f"Fair price {fmt_inr(b['fair'])} per piece: material {fmt_inr(b['material'])}"
            f" + labour {hours} h × {fmt_inr(b['hourly_wage'])} = {fmt_inr(b['labour'])}"
            f" + overheads {fmt_inr(b['overhead'])} + group margin {fmt_inr(b['margin'])}."
            f" Minimum (no margin) {fmt_inr(b['minimum'])}."
            f" Quote for {b['quantity']} {product}: {fmt_inr(b['quote_total'])}.")
    if b["uplift"] > 0:
        text += f" A guess of {fmt_inr(b['guess'])} would lose {fmt_inr(b['uplift'])}."
    return text + " (Sample costs, illustrative.)"
