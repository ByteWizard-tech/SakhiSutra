# Channel Phase 0 spikes (throwaway)

| # | Spike | Validates (Given/When/Then) | Risk |
|---|---|---|---|
| 001 | telegram-httpx | Given only `httpx`, when the bot long-polls, then text, inline-button round-trips, voice/photo download and audio sending all work | Medium |
| 002 | bhashini-voice | Given a Telegram OGG/Opus voice note, when sent to Bhashini ASR (kn) → translate (en), then we get usable English; and en → kn TTS gives audio Telegram can play | High |

Output files (audio, photos) are gitignored. Keys go in `.env` (gitignored): `TELEGRAM_BOT_TOKEN`, `BHASHINI_USER_ID`, `BHASHINI_API_KEY`.

```
$env:PYTHONUTF8 = "1"
.venv\Scripts\python channel\spikes\002-bhashini-voice\spike.py roundtrip
.venv\Scripts\python channel\spikes\001-telegram-httpx\bot.py
.venv\Scripts\python channel\spikes\002-bhashini-voice\spike.py asr channel\spikes\001-telegram-httpx\voice_<id>.ogg
```

## Found so far (28 Nov, no real keys yet)

- Both services are reachable from this machine. Telegram answers a bad token with 401 `Unauthorized`.
- Bhashini config call is **POST** (the docs never say). It checks the **language sequence first, then the
  pipelineId, then the key**:
  - asr(kn) → translation(kn→en) → tts(kn) is refused: "Invalid Language Sequence!". A chain must flow, so
    inbound (kn→en) and outbound (en→kn + TTS) are **two separate pipelines** in the real build.
  - pipelineId `64392f96daac500b55c543cd` (MeitY, not in the gitbook docs) **exists**: a made-up id gets
    "Pipeline model with the request PipelineId does not exist"; ours moves on to "Error in fetching ulcaApiKey".
- Local audio path works: stdlib `wave` → WAV; ffmpeg 9.0.1 (already installed via winget) converts WAV ↔ OGG/Opus ↔ FLAC.

## Verdict: PARTIAL (blocked on keys)

### Still open (needs keys)
- 002: does ASR accept `ogg` @ 48 kHz as-is, or only after ffmpeg → wav/flac 16 kHz? (`roundtrip` and `asr` try all three)
- 002: Kannada transcript quality on a real phone voice note; latency per call.
- 002: TTS sample rate/format (docs example: wav, 22050 Hz).
- 001: does `sendVoice` with WAV show as a voice note, or only OGG/Opus? (`/audio` sends both + `sendAudio`)
- 001: callback data size for real ids (limit 64 bytes; `approve_payout:o_123` is fine).

### Recommendation so far
- Keep httpx for both; no new dependency.
- Two Bhashini pipelines: inbound `asr+translation(lang→en)`, outbound `translation(en→lang)+tts`.
  Cache each config response (serviceIds, callbackUrl, key) instead of calling config per message.
- If ASR refuses OGG, ffmpeg is a system binary (not a pip package): add it to README setup, not requirements.
