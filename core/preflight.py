"""Before a demo: python -m core.preflight   (PASS/FAIL per line; exit 1 if any FAIL)

Checks every key in .env.example is set (names only, values never printed), Gemini answers one call, the store is
writable, the ledger chain verifies and a valid reference photo is set. Never calls Sarvam AI (paid after credits).
"""
import os
import sqlite3
import sys
from pathlib import Path

from core import config, llm
from core.photos import photo_url_ok

ENV_EXAMPLE = Path(__file__).resolve().parent.parent / ".env.example"


OPTIONAL = {"SAMPLE_PHOTO_URL", "DASHBOARD_ORIGINS", "SARVAM_CACHE_DIR", "LYZR_USER_ID"}  # same-origin dashboard: no CORS; Docker sets the cache dir; Lyzr user id has a fallback


def env_keys() -> dict[str, str]:
    """.env.example key -> its default ("" if none)."""
    return dict(l.split("=", 1) for l in ENV_EXAMPLE.read_text().splitlines() if "=" in l and not l.startswith("#"))


def required(keys: dict[str, str]) -> list[str]:
    """Keys with no default; Lyzr only when ORCHESTRATOR=lyzr, Supabase DB keys only when STORE=supabase."""
    skip = set(OPTIONAL)
    if config.ORCHESTRATOR != "lyzr":
        skip |= {"LYZR_API_KEY", "LYZR_AGENT_ID"}
    return [k for k, default in keys.items() if not default and k not in skip]


def checks():
    """Yields (ok, line); ok None = information only."""
    keys = env_keys()
    need = required(keys)
    missing = [k for k in need if not os.getenv(k)]
    yield not missing, "required env keys set" if not missing else "env keys missing: " + ", ".join(missing)
    unset = [k for k in keys if k not in need and not os.getenv(k)]
    if unset:
        yield None, "optional, unset (defaults apply): " + ", ".join(unset)
    if config.GEMINI_API_KEY:
        reply = llm.complete('Reply with the single word OK.', temperature=0)
        yield bool(reply), f"Gemini answered ({llm.last_model})" if reply else "Gemini: no answer (see warnings)"
    else:
        yield False, "Gemini: GEMINI_API_KEY not set (offline rules will answer)"
    try:
        from core.orchestrator import default_store
        store = default_store()
        if config.STORE == "sqlite":
            con = sqlite3.connect(config.SQLITE_PATH)
            con.execute("begin immediate")  # takes the write lock without writing anything
            con.rollback()
            con.close()
        yield True, f"store writable ({type(store).__name__}" + (f", {config.SQLITE_PATH})" if config.STORE == "sqlite" else ")")
        from core.ledger import verify_chain
        ok, bad = verify_chain(store.ledger_rows())
        yield ok, "ledger chain verified" if ok else f"ledger chain BROKEN at seq {bad}"
    except Exception as exc:
        yield False, f"store: {type(exc).__name__}: {exc}"
    ref = config.REFERENCE_PHOTO_URL
    yield photo_url_ok(ref), ("reference photo set" if photo_url_ok(ref) else
                              "reference photo: REFERENCE_PHOTO_URL " + ("invalid (https, not Telegram)" if ref else "not set"))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    fails = 0
    for ok, line in checks():
        fails += ok is False
        print({True: "PASS  ", False: "FAIL  ", None: "INFO  "}[ok] + line)
    print("PREFLIGHT PASSED" if not fails else f"PREFLIGHT: {fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    sys.exit(main())
