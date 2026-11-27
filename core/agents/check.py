"""Check agent: vision comparison with the reference piece. Returns a flag reason, never a rejection."""
from core import llm

UNAVAILABLE = "Automatic check unavailable; leader please review."


def judge(sample_url: str | None, reference_url: str | None) -> tuple[bool, str]:
    """(looks_ok, reason). Offline, missing reference or model error -> not ok with UNAVAILABLE (leader decides)."""
    if not sample_url or not reference_url:
        return False, UNAVAILABLE
    verdict = llm.judge_photo(sample_url, reference_url)
    return verdict if verdict else (False, UNAVAILABLE)
