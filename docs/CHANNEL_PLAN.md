# CHANNEL_PLAN — Person B (Nithin): Telegram bot, voice, photos, dashboard

Owns `channel/` and `dashboard/`, branch `channel`. Core (Omesh) is consumed only through
`from core import handle_event, register_member, member_for_telegram, run_daily_check` (APP_FLOW "For Nithin").
Same principles as Core: free APIs only, runs offline, nothing new in `requirements.txt` unless agreed.

## 0. Design in one picture

```
Telegram (long-poll getUpdates, httpx)
   │ update
   ▼
channel/bot.py ──► to_event(update) ──► core.handle_event(event) ──► list[OutboundMessage]
   │                    ▲                                                   │
   │          bhashini.asr + translate(→en)                    bhashini.translate(en→lang)
   │          photos.upload → photo_url                        bhashini.tts if speak=true
   ▼                                                                         ▼
/join <code> → core.register_member                     telegram.send(chat, text, buttons, audio)

dashboard/index.html (static, vanilla JS) ──GET + Bearer──► core.api (uvicorn)
```

**Key choices (lazy and within the locked stack):**
- **Telegram via raw Bot API over `httpx`** (already pinned). No `python-telegram-bot`, so no new dependency.
  Long polling (`getUpdates`), no webhook, so no public URL is needed for the demo.
- **Bhashini via REST over `httpx`**. No key → offline mode: text only, English, voice notes get
  "Please type your message" and `speak` messages go out as text. Same offline idea as Core.
- **Dashboard = one static HTML file** with vanilla JS calling the 4 GET endpoints. No Streamlit/React, no build,
  no new package. The leader pastes `DASHBOARD_TOKEN` once (kept in `sessionStorage`).
- **Photos go to Supabase Storage**, never a Telegram file URL: that URL contains the bot token, and Core writes
  `photo_url` into the ledger and DB. Offline/no Supabase → send `photo_url=None`; Core then raises a flag with
  `approve_photo` (APP_FLOW §5), so the flow still completes.

## 1. Files

```
channel/
  __init__.py
  telegram.py   get_updates(offset), send_message(chat, text, buttons), send_audio(chat, bytes),
                get_file_bytes(file_id), answer_callback(id)          — httpx only
  bhashini.py   asr(audio, lang) -> str|None, translate(text, src, tgt) -> str|None, tts(text, lang) -> bytes|None
                every function returns None on no key / error / timeout (never raises)
  photos.py     upload(bytes, name) -> url|None                        — Supabase Storage
  bot.py        main loop: update -> InboundEvent -> handle_event -> deliver; /start, /join, /lang;
                daily check at 09:00 IST; python -m channel.bot
  tests/        pytest with httpx.MockTransport; keys forced empty; never hits the network
dashboard/
  index.html    token box, orders, per-order progress (behind highlighted), flags, ledger + "chain verified" badge
```

## 2. Mapping rules (bot.py)

| Telegram update | InboundEvent |
|---|---|
| text message | `kind="text"`, `text` (translated to English if `lang != "en"`), `original_text` = what she typed |
| voice message | download OGG → `asr` → `original_text`; `translate` → `text`; `kind="voice"` |
| photo | largest size → `photos.upload` → `photo_url`; caption → `text` (`reference` sets the reference piece) |
| callback_query | `kind="button"`, `button_value` = callback data exactly; always `answerCallbackQuery` |
| `/join 1234` | `register_member(tg_user_id, "1234")`; reply to `to_member_id` (or `tg:<id>` → same chat) |
| unregistered user | "Please send /join followed by your 4-digit code." (no Core call) |

Every event: `member_id, group_id = member_for_telegram(tg_user_id)`, `lang` = member's language
(required by the contract), `ts = datetime.now(ZoneInfo("Asia/Kolkata"))` (offset-aware).

**Deliver** each OutboundMessage: look up the recipient's Telegram id (in a private chat, chat id = user id);
translate `text` to her language; inline keyboard with `callback_data = button.value`; if `speak`, also send TTS audio.
A recipient with no linked phone is **logged and skipped**, never an error (most of the 12 demo members will not
have phones). Button labels are translated too; values never are.

Dedupe on `update_id` (keep the offset); Core's handlers are already idempotent on `button_value`.

## 3. Build order

Each step ends with `pytest channel/tests -q` green and a commit on `channel`. Merge to `main` at least every two days.

### Phase 0 — Kickoff with Omesh + spikes (28 – 29 Nov)
- 0.1 Agree the open items in §5 (contract, `.env.example`, API paths, dashboard framework).
- 0.2 Keys into `.env`: `TELEGRAM_BOT_TOKEN` (BotFather), Bhashini user id + API key, Supabase (shared with Omesh).
- 0.3 Spike A: httpx echo bot — text, inline button round-trip, send an audio file.
- 0.4 Spike B: Bhashini — does ASR accept Telegram's OGG/Opus directly? Kannada ASR → translate → TTS on one real
  voice note. If OGG is refused, decide on `ffmpeg` (system binary, not a pip package) to convert to WAV/FLAC.
  Verify the pipeline/endpoint details from the Bhashini docs; do not hard-code anything you have not seen work.

### Phase 1 — Text bot on Core (30 Nov – 4 Dec)
- 1.1 `channel/telegram.py` + tests (MockTransport: send with buttons, getUpdates offset, callback answer).
- 1.2 `bot.py`: `/start`, `/join`, text → `handle_event`, deliver with buttons, callback → button event.
- 1.3 Deliver to other members (leader taps Approve split → each member gets her task in her chat).
- 1.4 Test: replay `demo/demo_order.json` through `deliver()` with a fake Telegram; assert every message is
  sent or logged-as-unlinked, and the buttons' callback data equals the values.
- **Checkpoint 1 (5 Dec):** leader types "500 cotton kurtas, delivery in 20 days" in Telegram → fair quote with
  Approve/Change; Approve → split proposal. Works with no Bhashini/Gemini keys.

### Phase 2 — Voice and photos (5 – 8 Dec)
- 2.1 `bhashini.py` + tests (MockTransport; no-key → None).
- 2.2 Voice in: OGG → ASR → translate → event. Kannada first.
- 2.3 Out: translate `text` and button labels; `speak=true` → TTS audio.
- 2.4 `photos.py` + photo events; leader photo captioned "reference" sets the reference piece.
- 2.5 Hindi (`/lang hi`), if Kannada is solid.

### Phase 3 — Dashboard and daily check (8 – 10 Dec)
- 3.1 `dashboard/index.html`: token input; `GET /api/groups/g_sakhi_01/orders`; click an order →
  progress (behind rows marked), flags, and the ledger with a green "Chain verified" / red
  "Chain broken at row N" badge from `chain_verified` / `first_bad_seq`. Rupees with `₹` + Indian grouping.
  Show the "illustrative figures" note. Serve with `python -m http.server`; add its origin to `DASHBOARD_ORIGINS`.
- 3.2 Daily check: once a day at 09:00 IST inside the bot loop, call `run_daily_check("g_sakhi_01")` and deliver.
- 3.3 Fill "For Person B" in `docs/FRONTEND_GUIDELINES.md` (static HTML, badge, colours).

### Phase 4 — Demo through real phones (11 – 12 Dec)
- 4.1 Two or three real phones (leader Savitha, Lakshmi, Rekha). The other members' taps and reports are replayed
  from a script through `handle_event`, and their messages are logged as unlinked. Leader + 7 member approvals
  must still trigger the payout.
- 4.2 Weak-network retries (httpx transport `retries=3`, resend on timeout) — **first thing to cut**.
- **Checkpoint 2 (12 Dec):** full arc (APP_FLOW §4) on Telegram, dashboard showing chain verified.

### Phase 5 — Submit (13 Dec)
- Record the backup video (CLI + bot + dashboard). Update README status and `progress.txt`. Submit in the afternoon.

**Cut order:** retries → Hindi → TTS (send text only) → photo upload (Core's manual `approve_photo` covers it).
**Never cut:** `/join`, buttons (payout approval), My account reply, the chain-verified badge.

## 4. Run (Windows notes)

```
uv venv --python 3.11
.venv\Scripts\activate
uv pip install -r requirements.txt tzdata
$env:PYTHONUTF8 = "1"
python -m core.db init
python -m channel.bot
```

Dashboard (two more terminals; same `.env`, so the API reads the bot's database):
```
$env:DASHBOARD_TOKEN = "<leader key>"; $env:DASHBOARD_ORIGINS = "http://localhost:8501"; python -m uvicorn core.api:app --port 8000
python -m http.server 8501 --bind localhost -d dashboard
```
Open http://localhost:8501 and enter the leader key. Rehearse on the full demo instead:
`python -m core.cli demo/demo_order.json --sqlite data/demo.db`, then start the API with `$env:SQLITE_PATH = "data/demo.db"`.

## 5. Open items to agree with Omesh (shared files, change only by agreement)

1. **Windows:** `zoneinfo` needs `tzdata` on Windows (not in `requirements.txt`); CLI prints `→ ₹ ✓` and crash on the
   cp1252 console without `PYTHONUTF8=1`. Seen 28 Nov: with both fixes 157 pass; `test_daily_check.py::test_cli` still fails
   because its subprocess prints with cp1252. Ask: add `tzdata` to requirements, fix stdout encoding in the CLIs.
2. **Reverse lookup:** Channel needs member_id → Telegram id to deliver. Ask for `telegram_for_member(member_id)` in
   `CoreAPI` (otherwise Channel reads `members.telegram_user_id` from the store, which crosses the boundary).
3. **Member language:** settled: `members.lang` exists (seed: `kn`), and Channel reads it. Still to agree: how `/lang hi`
   changes it (Channel writing to Core's store, or a small Core function).
4. **`.env.example` additions:** `BHASHINI_USER_ID`, `SUPABASE_PHOTO_BUCKET`, `CHANNEL_DEFAULT_LANG` (and whatever Spike B shows
   Bhashini needs).
5. **Photo URLs:** confirm Core accepts a Supabase Storage URL (public bucket or long-lived signed URL) and that Telegram file URLs
   are never passed in.
6. **API paths:** accept the 4 GET paths in BACKEND_STRUCTURE §6 as they are.
7. **Dashboard framework:** static HTML (this plan) instead of Streamlit/React.
