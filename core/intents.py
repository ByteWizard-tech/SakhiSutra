"""Message -> {"intent", "fields", "source"}. Gemini when a key is set, otherwise deterministic rules."""
import json
import re

from core import llm

INTENTS = {"new_order", "progress_update", "account_query", "unknown"}

PROMPT = """You classify one message from a women's self-help group chat about bulk orders (e.g. kurtas, bags).
The message may be English, Kannada or Hindi, in any script. Reply with ONE JSON object only: no prose, no code fence.
Use exactly one of these four shapes. Numbers are integers. Leave out a field you cannot find.

1. new_order: the leader announces an order. Fields: quantity (pieces ordered), deadline_days (days; 1 week = 7),
   product (optional).
   Example: "500 cotton kurtas, delivery in 20 days" ->
   {{"intent": "new_order", "fields": {{"quantity": 500, "deadline_days": 20, "product": "cotton kurtas"}}}}
2. progress_update: a member reports work done or a delay. Fields: pieces (finished now), delayed (true/false).
   Example: "I finished 10 kurtas but my machine broke" ->
   {{"intent": "progress_update", "fields": {{"pieces": 10, "delayed": true}}}}
3. account_query: a member asks about her own earnings, payment or pieces submitted. Fields: none.
   Example: "How much have I earned?" -> {{"intent": "account_query", "fields": {{}}}}
4. unknown: anything else. Fields: none.
   Example: "hello" -> {{"intent": "unknown", "fields": {{}}}}

Message: {text!r}"""


_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
          "sixteen seventeen eighteen nineteen").split()
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if i > 1}
_WORDS = {w: i for i, w in enumerate(_UNITS)} | _TENS
ACCOUNT = r"\b(earn|earned|earning|earnings|account|hisaab|how many pieces|money|payment|payments|paid|salary)\b"
DELAY = r"\b(delay|delayed|late|behind|can't|cannot|cant|sick|unwell|ill|broke|broken|problem|problems|stuck)\b"
DONE = r"\b(finished|finish|done|completed|complete|made|stitched|ready)\b"


def words_to_numbers(t: str) -> str:
    """'ten' -> '10', 'twenty five'/'twenty-five' -> '25', '(a|one) hundred' -> '100' (one to hundred)."""
    t = re.sub(r"\b(?:a|one)\s+hundred\b|\bhundred\b", "100", t)
    tens = "|".join(_TENS)
    t = re.sub(rf"\b({tens})[\s-]+({'|'.join(_UNITS[1:10])})\b", lambda m: str(_TENS[m[1]] + _UNITS.index(m[2])), t)
    return re.sub(rf"\b({'|'.join(_WORDS)})\b", lambda m: str(_WORDS[m[1]]), t)


def parse_rules(text: str) -> dict:
    t = words_to_numbers(text.lower().replace("’", "'").strip())
    if re.search(ACCOUNT, t):
        return {"intent": "account_query", "fields": {}}
    days = re.search(r"(\d+)\s*(days?|weeks?)\b", t)
    if days:
        rest = t[:days.start()] + t[days.end():]  # so the day count is never read as the quantity
        order = re.search(r"(\d+)\s+([a-z][a-z ]*?)\s*(?:,|\b(?:delivery|within|in|by|for|due)\b|$)", rest)
        if order:
            n = int(days.group(1)) * (7 if days.group(2).startswith("week") else 1)
            return {"intent": "new_order", "fields": {
                "quantity": int(order.group(1)), "product": order.group(2).strip(), "deadline_days": n}}
    delayed = bool(re.search(DELAY, t))
    done = re.search(r"(\d+)", t)
    if delayed or (done and re.search(DONE, t)):
        fields = {"delayed": delayed}
        if done:
            fields["pieces"] = int(done.group(1))
        return {"intent": "progress_update", "fields": fields}
    return {"intent": "unknown", "fields": {}}


NUMBER_FIELDS = ("quantity", "deadline_days", "pieces")
PIECE_ALIASES = ("quantity", "count", "number")  # progress_update: Gemini sometimes names the count differently


def _normalize(d) -> dict | None:
    """Gemini's reply -> {"intent", "fields"} or None (then the rules answer). Lenient on shape, strict on numbers:
    a missing "fields" is {}, count aliases are mapped, but non-integer or negative numbers are rejected."""
    if not isinstance(d, dict) or d.get("intent") not in INTENTS:
        return None
    f = d.get("fields", {})
    if f is None:
        f = {}
    if not isinstance(f, dict):
        return None
    f = dict(f)
    if d["intent"] == "progress_update" and "pieces" not in f:
        alias = next((k for k in PIECE_ALIASES if k in f), None)
        if alias:
            f["pieces"] = f.pop(alias)
    if d["intent"] == "new_order" and "quantity" not in f and "pieces" in f:
        f["quantity"] = f.pop("pieces")
    for k in NUMBER_FIELDS + ("count", "number"):
        if k in f and (isinstance(f[k], bool) or not isinstance(f[k], int) or f[k] < 0):
            return None
    if d["intent"] == "new_order" and not {"quantity", "deadline_days"} <= f.keys():
        return None
    return {"intent": d["intent"], "fields": f}


def from_reply(raw: str | None) -> dict | None:
    """An LLM's JSON reply (Gemini or Lyzr) -> normalized intent, or None."""
    if not raw:
        return None
    try:
        return _normalize(json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip()))
    except json.JSONDecodeError:
        return None


def parse_intent(text: str) -> dict:
    if norm := from_reply(llm.complete(PROMPT.format(text=text), temperature=0)):  # same message -> same parse
        return {**norm, "source": "gemini"}
    return {**parse_rules(text), "source": "rules"}
