"""Thin Gemini wrapper. Only module that imports google.genai. Returns None when offline or on error."""
import logging

from core import config

log = logging.getLogger("sakhisutra.llm")


def _client():
    from google import genai
    from google.genai import types
    return genai.Client(api_key=config.GEMINI_API_KEY,
                        http_options=types.HttpOptions(timeout=config.GEMINI_TIMEOUT_S * 1000))  # ms


def complete(prompt: str) -> str | None:
    if not config.GEMINI_API_KEY:
        return None
    try:
        client = _client()  # keep a reference: google-genai closes its HTTP client when the Client is garbage-collected
        resp = client.models.generate_content(model=config.GEMINI_MODEL, contents=prompt)
        return resp.text
    except Exception as exc:  # any API/network failure falls back to rules (APP_FLOW §5)
        log.warning("Gemini text call failed, using rules: %s: %s", type(exc).__name__, exc)
        return None


PHOTO_PROMPT = """Image 1 is the group's agreed reference piece. Image 2 is a member's sample.
Compare stitching, finish, size and colour. Reply with JSON only: {"match": true|false, "reason": "<one short sentence>"}"""


def judge_photo(sample_url: str, reference_url: str) -> tuple[bool, str] | None:
    """(match, reason) from Gemini vision, or None offline/on error. Never a rejection; the group decides."""
    if not config.GEMINI_API_KEY:
        return None
    try:
        import json

        import httpx
        from google.genai import types
        parts = []
        for url in (reference_url, sample_url):
            r = httpx.get(url, timeout=config.PHOTO_DOWNLOAD_TIMEOUT_S)
            r.raise_for_status()
            parts.append(types.Part.from_bytes(data=r.content, mime_type=r.headers.get("content-type", "image/jpeg")))
        client = _client()  # keep a reference: google-genai closes its HTTP client when the Client is garbage-collected
        resp = client.models.generate_content(model=config.GEMINI_MODEL, contents=[PHOTO_PROMPT, *parts])
        d = json.loads(resp.text.strip().removeprefix("```json").removesuffix("```").strip())
        return bool(d["match"]), str(d["reason"])[:config.VISION_REASON_MAX_CHARS]
    except Exception as exc:  # any failure -> leader reviews manually (agreed fallback)
        log.warning("Gemini vision call failed, leader will review: %s: %s", type(exc).__name__, exc)
        return None
