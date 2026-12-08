"""All tunable numbers. Values marked PLACEHOLDER are NOT DECIDED; demo figures are illustrative."""
import os

from dotenv import load_dotenv

load_dotenv()


def _num(key, default, cast=int):
    return cast(os.getenv(key, default))


MATERIAL_PER_PIECE = _num("MATERIAL_PER_PIECE", 160)            # illustrative
LABOUR_HOURS_PER_PIECE = _num("LABOUR_HOURS_PER_PIECE", 1.5, float)  # illustrative
HOURLY_WAGE = _num("HOURLY_WAGE", 60)            # PLACEHOLDER: NOT DECIDED (wage source)
OVERHEAD_PER_PIECE = _num("OVERHEAD_PER_PIECE", 15)  # PLACEHOLDER: NOT DECIDED (estimation)
MARGIN_PER_PIECE = _num("MARGIN_PER_PIECE", 35)  # PLACEHOLDER: NOT DECIDED (margin %)
GUESS_PRICE_PER_PIECE = _num("GUESS_PRICE_PER_PIECE", 210)  # illustrative comparison
QC_BUFFER_DAYS = _num("QC_BUFFER_DAYS", 8)       # PLACEHOLDER: NOT DECIDED
TRACK_BEHIND_RATIO = _num("TRACK_BEHIND_RATIO", 0.7, float)  # PLACEHOLDER: NOT DECIDED
CAPACITY_TIGHT_FACTOR = _num("CAPACITY_TIGHT_FACTOR", 1.1, float)  # PLACEHOLDER: NOT DECIDED; warn below 110%
MIN_REALLOCATION_PIECES = _num("MIN_REALLOCATION_PIECES", 1)  # PLACEHOLDER: NOT DECIDED
VISION_REASON_MAX_CHARS = _num("VISION_REASON_MAX_CHARS", 300)  # PLACEHOLDER: keeps spoken replies short
PENDING_REPLY_TIMEOUT_MIN = _num("PENDING_REPLY_TIMEOUT_MIN", 30)  # PLACEHOLDER: NOT DECIDED
CANCEL_WORDS = ("cancel", "ರದ್ದು", "रद्द")
REFERENCE_PHOTO_URL = os.getenv("REFERENCE_PHOTO_URL", "")  # PLACEHOLDER: the group's agreed reference piece
SUPPORTED_LANGS = {"kn": "Kannada", "hi": "Hindi", "en": "English"}  # /lang codes Channel can set
DEFAULT_LANG = os.getenv("DEFAULT_LANG", "kn")  # used only for an unknown member
APPROVAL_RULE = os.getenv("APPROVAL_RULE", "majority")  # majority (leader + more than half of members) | leader
STORE = os.getenv("STORE", "sqlite")  # sqlite | memory | supabase
SQLITE_PATH = os.getenv("SQLITE_PATH", "data/sakhisutra.db")
DASHBOARD_TOKEN = os.getenv("DASHBOARD_TOKEN", "")  # leader's dashboard bearer token; empty = API locked
DASHBOARD_ORIGINS = [o.strip() for o in os.getenv("DASHBOARD_ORIGINS", "").split(",") if o.strip()]  # CORS
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# Tried in order; the next one only on 429/503/504/overload/timeout. 2.5-flash: 404 for new keys (28 Nov 2026).
GEMINI_MODELS = [m.strip() for m in os.getenv("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.5-flash").split(",")
                 if m.strip()]
GEMINI_MODEL = GEMINI_MODELS[0]  # first choice, for display
GEMINI_TIMEOUT_S = _num("GEMINI_TIMEOUT_S", 10)
PHOTO_DOWNLOAD_TIMEOUT_S = _num("PHOTO_DOWNLOAD_TIMEOUT_S", 20)
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
ORCHESTRATOR = os.getenv("ORCHESTRATOR", "local")  # local | lyzr
LYZR_API_KEY = os.getenv("LYZR_API_KEY", "")
LYZR_AGENT_ID = os.getenv("LYZR_AGENT_ID", "")  # the intent agent made in Lyzr Studio
LYZR_USER_ID = os.getenv("LYZR_USER_ID", "")  # Lyzr account user id from the Deploy tab; unset -> "sakhisutra-core"
# Lyzr Agent API v3 inference (Deploy tab of the agent, 1 Dec 2026)
LYZR_API_URL = os.getenv("LYZR_API_URL", "https://agent-prod.studio.lyzr.ai/v3/inference/chat/")
LYZR_TIMEOUT_S = _num("LYZR_TIMEOUT_S", 10)
