# TECH_STACK — locked versions (Core)

Versions checked against PyPI on 27 Nov 2026. Do not add a package not listed here without updating this file first.

## Runtime

| Item | Version | Why |
|---|---|---|
| Python | **3.11.x** (managed by `uv`; the machine default is 3.14, so don't use that) | Agreed team version |
| uv | installed at `~/.local/bin/uv` | venv plus installs: `uv venv --python 3.11` |

## Python packages (`requirements.txt`, shared with Person B)

| Package | Pin | Used for |
|---|---|---|
| fastapi | 0.165.0 | `core/api.py` read-only dashboard API |
| uvicorn | 0.54.0 | serving the API |
| pydantic | 2.14.4 | contract models in `shared/contract.py` |
| supabase | 2.34.1 | `SupabaseStore` (live Postgres plus storage) |
| google-genai | 3.6.1 | Gemini text (intent and explanations) plus vision (Check agent) |
| python-dotenv | 1.2.4 | load `.env` |
| pytest | 9.2.0 | tests |
| httpx | 0.28.1 | FastAPI TestClient; downloading photo bytes for Check |
| tzdata | 2026.6 | IANA time zones for `zoneinfo` (Asia/Kolkata) on Windows, which has no system tz database |

Every CLI calls `sys.stdout.reconfigure(encoding="utf-8")` at entry, so ₹ and → print on Windows consoles.

Standard library only for: hashing (`hashlib.sha256`), canonical JSON (`json.dumps(sort_keys=True, separators=(",",":"), ensure_ascii=False)`), dates (`datetime`, `zoneinfo` Asia/Kolkata), CLI (`argparse`).

**Not used:** SQLAlchemy. Core talks to Supabase through `supabase-py` inside `SupabaseStore` only, and agents never touch the DB client. (The generic skill template mentions SQLAlchemy; that is overridden here.) No frontend stack lives in Core.

## External services (all free)

| Service | Use | Env var |
|---|---|---|
| Gemini API free tier | model `gemini-3.5-flash-lite` (text and vision). Models come from `GEMINI_MODELS` (ordered; falls back to the next on 429/503/504/overload/timeout). Tested 28 Nov 2026 with a new key: `gemini-2.5-flash` returns 404 ("no longer available to new users"), `3.7-flash`/`3.8-flash` hit the 10 s deadline (504), `3.5-flash` was overloaded (503), and `3.5-flash-lite` answered in about 1.4 s. | `GEMINI_API_KEY` |
| Supabase free tier | Postgres plus storage | `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` |
| Sarvam AI (Channel only) | speech-to-text, translation, text-to-speech for Kannada/Hindi (replaces Bhashini, dropped 30 Nov 2026). **Not free forever:** ₹100 free credits, then paid usage. So tests never call it, and Channel caches spoken replies (same text + language → reuse the audio). Core never imports it. | `SARVAM_API_KEY` |
| Lyzr Agent API | `ORCHESTRATOR=lyzr`: intent understanding only, over plain `httpx` (no Lyzr SDK, no new package). POST `LYZR_API_URL` (default v3 inference chat) with `x-api-key`; any failure or 10 s timeout falls back to the local parser. **Never called live yet** (`python -m core.lyzr_check` once credits arrive). | `LYZR_API_KEY`, `LYZR_AGENT_ID` |

## Config (`core/config.py`, env with defaults)

| Key | Default | Status |
|---|---|---|
| `MATERIAL_PER_PIECE` | 160 | illustrative |
| `LABOUR_HOURS_PER_PIECE` | 1.5 | illustrative |
| `HOURLY_WAGE` | 60 | **PLACEHOLDER**: wage source not decided |
| `OVERHEAD_PER_PIECE` | 15 | **PLACEHOLDER**: estimation method not decided |
| `MARGIN_PER_PIECE` | 35 | **PLACEHOLDER**: margin % not decided |
| `GUESS_PRICE_PER_PIECE` | 210 | illustrative comparison |
| `QC_BUFFER_DAYS` | 8 | **PLACEHOLDER**: member due date = order deadline − buffer |
| `TRACK_BEHIND_RATIO` | 0.7 | **PLACEHOLDER**: behind if cumulative < 70% of expected |
| `CAPACITY_TIGHT_FACTOR` | 1.1 | **PLACEHOLDER**: split warns when capacity < 110% of quantity |
| `MIN_REALLOCATION_PIECES` | 1 | **PLACEHOLDER** |
| `PENDING_REPLY_TIMEOUT_MIN` | 30 | **PLACEHOLDER**: leader's Change reply expires |
| `VISION_REASON_MAX_CHARS` | 300 | **PLACEHOLDER**: keeps spoken flag reasons short |
| `REFERENCE_PHOTO_URL` | empty | **PLACEHOLDER**: or the leader sends a photo captioned "reference" |
| `APPROVAL_RULE` | `majority` | `majority` (leader + more than half of members) or `leader` |
| `STORE` | `sqlite` | `sqlite`, `memory` (tests) or `supabase` |
| `SQLITE_PATH` | `data/sakhisutra.db` | gitignored |
| `ORCHESTRATOR` | `local` | `local` or `lyzr` (stub; needs `LYZR_API_KEY`) |
| `DASHBOARD_TOKEN` | empty | leader's API bearer token; empty = API refuses everyone |
| `DASHBOARD_ORIGINS` | empty | CORS origins, comma-separated |
| `GEMINI_MODELS` | `gemini-3.5-flash-lite,gemini-3.5-flash` | tried in order; next only on 429/503/504/overload/timeout, then rules |
| `GEMINI_TIMEOUT_S` | 10 | per Gemini call |
| `PHOTO_DOWNLOAD_TIMEOUT_S` | 20 | Check agent image download |

## Install

Either tool works with the same `requirements.txt`. Plain pip was verified on 27 Nov 2026 in a fresh
Python 3.11.15 venv (`pip 24.0`): exit 0, `pip check` clean, full test suite green.

```bash
# plain pip
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# or uv
uv venv --python 3.11 && source .venv/bin/activate
uv pip install -r requirements.txt
```

## Commands

```bash
pytest -q
python -m core.cli demo/demo_order.json                 # in-memory replay of the finale demo
python -m core.cli demo/demo_order.json --sqlite data/demo.db
python -m core.db init [--reset]                        # create tables + seed for STORE
python -m core.seed --codes                             # members' join codes for /join
python -m core.daily_check [--as-of YYYY-MM-DD]          # Track for silent members
python -m core.llm_check                                # live Gemini intent check (needs key)
DASHBOARD_TOKEN=... uvicorn core.api:app --reload
```
