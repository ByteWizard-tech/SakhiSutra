from pathlib import Path

ENV = Path(__file__).parent.parent / ".env.example"
NON_SECRET_DEFAULTS = {"GEMINI_MODEL", "GEMINI_MODELS", "STORE", "ORCHESTRATOR", "GEMINI_TIMEOUT_S", "PHOTO_DOWNLOAD_TIMEOUT_S",
                       "SQLITE_PATH", "CHANNEL_DEFAULT_LANG"}


def _pairs():
    lines = [l for l in ENV.read_text().splitlines() if l.strip() and not l.startswith("#")]
    return dict(l.split("=", 1) for l in lines)


def test_channel_keys_present():
    p = _pairs()
    assert {"SARVAM_API_KEY", "CHANNEL_DEFAULT_LANG", "SUPABASE_PHOTO_BUCKET"} <= p.keys()
    assert not any(k.startswith("BHASHINI") for k in p)
    assert p["CHANNEL_DEFAULT_LANG"] == "kn"


def test_no_values_except_non_secret_defaults():
    p = _pairs()
    assert {k: v for k, v in p.items() if v and k not in NON_SECRET_DEFAULTS} == {}
