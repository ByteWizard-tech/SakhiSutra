"""Thin Gemini wrapper. Only module that imports google.genai. Returns None when offline or on error."""
from core import config


def complete(prompt: str) -> str | None:
    if not config.GEMINI_API_KEY:
        return None
    try:
        from google import genai
        client = genai.Client(api_key=config.GEMINI_API_KEY)
        resp = client.models.generate_content(model=config.GEMINI_MODEL, contents=prompt)
        return resp.text
    except Exception:  # any API/network failure falls back to rules (APP_FLOW §5)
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
        from google import genai
        from google.genai import types
        parts = []
        for url in (reference_url, sample_url):
            r = httpx.get(url, timeout=20)
            r.raise_for_status()
            parts.append(types.Part.from_bytes(data=r.content, mime_type=r.headers.get("content-type", "image/jpeg")))
        client = genai.Client(api_key=config.GEMINI_API_KEY)
        resp = client.models.generate_content(model=config.GEMINI_MODEL, contents=[PHOTO_PROMPT, *parts])
        d = json.loads(resp.text.strip().removeprefix("```json").removesuffix("```").strip())
        return bool(d["match"]), str(d["reason"])[:300]
    except Exception:  # any failure -> leader reviews manually (agreed fallback)
        return None
