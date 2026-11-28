"""Thin Gemini wrapper. Only module that imports google.genai. Returns None when offline or on error.

Models are tried in the order of config.GEMINI_MODELS: on a busy/slow answer (429, 503, 504, overload, timeout)
the next model is tried once; any other error, or the last model failing, returns None and the caller falls
back (intent rules, or the leader reviewing a photo). Each call has the GEMINI_TIMEOUT_S timeout.
"""
import logging

from core import config

log = logging.getLogger("sakhisutra.llm")
RETRY_CODES = {429, 503, 504}
RETRY_WORDS = ("OVERLOAD", "UNAVAILABLE", "DEADLINE", "RESOURCE_EXHAUSTED", "TIMEOUT", "TIMED OUT")
last_model: str | None = None  # model that produced the latest answer (for core.llm_check and logs)


def _client():
    from google import genai
    from google.genai import types
    return genai.Client(api_key=config.GEMINI_API_KEY,
                        http_options=types.HttpOptions(timeout=config.GEMINI_TIMEOUT_S * 1000))  # ms


def retryable(exc: Exception) -> bool:
    """Busy or slow, so another model may answer: 429/503/504, overload, or a timeout."""
    if getattr(exc, "code", None) in RETRY_CODES or isinstance(exc, TimeoutError):
        return True
    try:
        import httpx
        if isinstance(exc, httpx.TimeoutException):
            return True
    except ImportError:  # pragma: no cover
        pass
    return any(w in str(exc).upper() for w in RETRY_WORDS)


def _generate(contents, what: str, **kwargs) -> str | None:
    """Text of the first model in GEMINI_MODELS that answers; None if none does."""
    global last_model
    last_model = None
    client = _client()  # keep a reference: google-genai closes its HTTP client when the Client is garbage-collected
    for i, model in enumerate(config.GEMINI_MODELS):
        try:
            text = client.models.generate_content(model=model, contents=contents, **kwargs).text
        except Exception as exc:
            more = i + 1 < len(config.GEMINI_MODELS)
            if retryable(exc) and more:
                log.warning("Gemini %s on %s busy (%s); trying %s", what, model, type(exc).__name__,
                            config.GEMINI_MODELS[i + 1])
                continue
            log.warning("Gemini %s failed on %s: %s: %s", what, model, type(exc).__name__, exc)
            return None
        last_model = model
        log.info("Gemini %s answered by %s", what, model)
        return text
    return None


def complete(prompt: str, temperature: float | None = None) -> str | None:
    """temperature=0 for deterministic parsing (intents); None = the model default."""
    if not config.GEMINI_API_KEY:
        return None
    try:
        kwargs = {}
        if temperature is not None:
            from google.genai import types
            kwargs["config"] = types.GenerateContentConfig(temperature=temperature)
        return _generate(prompt, "text", **kwargs)
    except Exception as exc:  # e.g. client construction; falls back to rules (APP_FLOW §5)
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
        text = _generate([PHOTO_PROMPT, *parts], "vision")
        if text is None:
            return None
        d = json.loads(text.strip().removeprefix("```json").removesuffix("```").strip())
        return bool(d["match"]), str(d["reason"])[:config.VISION_REASON_MAX_CHARS]
    except Exception as exc:  # any failure -> leader reviews manually (agreed fallback)
        log.warning("Gemini vision call failed, leader will review: %s: %s", type(exc).__name__, exc)
        return None
