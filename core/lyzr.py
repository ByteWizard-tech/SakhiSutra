"""Lyzr Agent API adapter: intent understanding only (same {"intent", "fields"} shape as core.intents).

POST LYZR_API_URL with header x-api-key and body {user_id, agent_id, session_id, message} (docs.lyzr.ai Agent API,
read 30 Nov 2026). The reply text is read from "response". Not run live yet: the field name and URL version (v2 vs
v3) must be confirmed with `python -m core.lyzr_check` once LYZR_API_KEY exists. Returns None on any failure.
"""
import logging

import httpx

from core import config
from core.intents import PROMPT, from_reply

log = logging.getLogger("sakhisutra.lyzr")


def chat(message: str, session_id: str = "sakhisutra-intents", client=None) -> str | None:
    body = {"user_id": "sakhisutra-core", "agent_id": config.LYZR_AGENT_ID, "session_id": session_id,
            "message": message}
    try:
        post = (client or httpx).post
        r = post(config.LYZR_API_URL, json=body, timeout=config.LYZR_TIMEOUT_S,
                 headers={"x-api-key": config.LYZR_API_KEY, "Content-Type": "application/json"})
        r.raise_for_status()
        data = r.json()
        return data.get("response") if isinstance(data, dict) else None
    except Exception as exc:  # timeout, HTTP error, bad JSON -> caller falls back to the local parser
        log.warning("Lyzr call failed: %s: %s", type(exc).__name__, exc)
        return None


def parse(text: str, client=None) -> dict | None:
    if not (config.LYZR_API_KEY and config.LYZR_AGENT_ID):
        return None
    return from_reply(chat(PROMPT.format(text=text), client=client))
