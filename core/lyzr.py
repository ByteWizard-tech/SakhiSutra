"""Lyzr Agent API adapter: intent understanding only (same {"intent", "fields"} shape as core.intents).

POST LYZR_API_URL (v3 inference/chat) with header x-api-key and body {user_id, agent_id, session_id, message};
a new session_id per message so nothing carries over. The agent's structured output (intent + fields with
quantity, deadline_days, product, pieces, delayed; null when not applicable) arrives as a JSON string in
"response". Lyzr is untrusted: null fields are dropped, an odd product is dropped, and any number that is not a
plain integer in range discards the whole reply. None on any failure -> the caller uses the local parser.
"""
import json
import logging
import re
from uuid import uuid4

import httpx

from core import config
from core.intents import PROMPT, _normalize

log = logging.getLogger("sakhisutra.lyzr")
RANGES = {"quantity": (1, 100_000), "pieces": (1, 100_000), "deadline_days": (1, 365)}
PRODUCT_MAX = 40
BAD_PRODUCT = re.compile(r'[{}\[\]"\\`]')


def chat(message: str, client=None) -> str | None:
    body = {"user_id": config.LYZR_USER_ID or "sakhisutra-core", "agent_id": config.LYZR_AGENT_ID,
            "session_id": f"{config.LYZR_AGENT_ID}-{uuid4().hex[:8]}", "message": message}
    try:
        post = (client or httpx).post
        r = post(config.LYZR_API_URL, json=body, timeout=config.LYZR_TIMEOUT_S,
                 headers={"x-api-key": config.LYZR_API_KEY, "Content-Type": "application/json"})
        r.raise_for_status()
        data = r.json()
        out = data.get("response") if isinstance(data, dict) else None
        return json.dumps(out) if isinstance(out, dict) else out
    except Exception as exc:  # timeout, HTTP error, bad JSON -> caller falls back to the local parser
        log.warning("Lyzr call failed: %s", type(exc).__name__)
        return None


def _first_json(text: str):
    """First JSON object in text (it may come wrapped in a code fence or prose)."""
    i = text.find("{")
    while i != -1:
        try:
            return json.JSONDecoder().raw_decode(text, i)[0]
        except json.JSONDecodeError:
            i = text.find("{", i + 1)
    return None


def clean(raw: str | None) -> dict | None:
    d = _first_json(raw) if raw else None
    if not isinstance(d, dict) or not isinstance(d.get("fields", {}), (dict, type(None))):
        return None
    f = {k: v for k, v in (d.get("fields") or {}).items() if v is not None}
    p = f.get("product")
    if p is not None and (not isinstance(p, str) or len(p) > PRODUCT_MAX or BAD_PRODUCT.search(p)):
        del f["product"]
    for k, (lo, hi) in RANGES.items():
        v = f.get(k)
        if v is not None and (type(v) is not int or not lo <= v <= hi):
            return None  # not a plain in-range integer: trust nothing from this reply
    if "delayed" in f and not isinstance(f["delayed"], bool):
        del f["delayed"]
    return _normalize({"intent": d.get("intent"), "fields": f})


def parse(text: str, client=None) -> dict | None:
    if not (config.LYZR_API_KEY and config.LYZR_AGENT_ID):
        return None
    return clean(chat(PROMPT.format(text=text), client=client))
