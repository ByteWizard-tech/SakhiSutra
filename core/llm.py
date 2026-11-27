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
