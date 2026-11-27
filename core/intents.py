"""Message -> {"intent", "fields"}. Gemini when a key is set, otherwise deterministic rules."""
import json
import re

from core import llm

INTENTS = {"new_order", "progress_update", "account_query", "unknown"}

PROMPT = """Classify this message from a women's self-help group chat. Reply with JSON only:
{{"intent": "new_order"|"progress_update"|"account_query"|"unknown",
 "fields": {{"product": str, "quantity": int, "deadline_days": int, "pieces": int, "delayed": bool}}}}
Include only the fields you find. Message: {text!r}"""


def parse_rules(text: str) -> dict:
    t = text.lower().strip()
    if re.search(r"\b(earn|earned|earning|account|hisaab|how many pieces)\b", t):
        return {"intent": "account_query", "fields": {}}
    days = re.search(r"(\d+)\s*days?", t)
    order = re.match(r"\D*?(\d+)\s+([a-z][a-z ]*?)\s*(?:,|\bdelivery\b|\bin\b|\bby\b|$)", t)
    if days and order:
        return {"intent": "new_order", "fields": {
            "quantity": int(order.group(1)), "product": order.group(2).strip(),
            "deadline_days": int(days.group(1))}}
    delayed = bool(re.search(r"\b(delay|delayed|late|behind|can't|cannot|sick|unwell)\b", t))
    done = re.search(r"(\d+)", t)
    if delayed or (done and re.search(r"\b(finished|done|completed|made|stitched|ready)\b", t)):
        fields = {"delayed": delayed}
        if done:
            fields["pieces"] = int(done.group(1))
        return {"intent": "progress_update", "fields": fields}
    return {"intent": "unknown", "fields": {}}


def _valid(d) -> bool:
    if not isinstance(d, dict) or d.get("intent") not in INTENTS or not isinstance(d.get("fields"), dict):
        return False
    f = d["fields"]
    ints_ok = all(isinstance(f[k], int) and f[k] >= 0 for k in ("quantity", "deadline_days", "pieces") if k in f)
    if d["intent"] == "new_order" and not {"quantity", "deadline_days"} <= f.keys():
        return False
    return ints_ok


def parse_intent(text: str) -> dict:
    raw = llm.complete(PROMPT.format(text=text))
    if raw:
        try:
            d = json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
            if _valid(d):
                return d
        except json.JSONDecodeError:
            pass
    return parse_rules(text)
