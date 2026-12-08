"""Sarvam AI over plain httpx: speech-to-text, translation, text-to-speech (docs.sarvam.ai, checked 30 Nov 2026).

Every public method returns None on no key / HTTP error / timeout / bad reply; nothing here raises.
Credits are limited (free ₹100), so translations and spoken replies are cached on disk and tests never call it.
"""
import base64
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path

import httpx

log = logging.getLogger("sakhisutra.channel")
BASE = "https://api.sarvam.ai"
BCP47 = {"kn": "kn-IN", "hi": "hi-IN", "en": "en-IN"}
STT_MODEL = "saaras:v4"
TRANSLATE_MODEL = "mayura:v1"  # 1000-char limit per call; we chunk below that
TRANSLATE_MODE = os.getenv("SARVAM_TRANSLATE_MODE") or "modern-colloquial"  # PLACEHOLDER: NOT DECIDED (formal?)
TTS_MODEL = "bulbul:v3"
TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER") or "kavya"  # PLACEHOLDER: NOT DECIDED (pick after listening)
TTS_RATE = 48000  # opus output needs 8/16/24/48 kHz; Telegram voice notes are 48 kHz
MAX_STT_S = 30  # REST speech-to-text limit
MAX_TTS_CHARS = 2500
CHUNK = 900


def _key(*parts) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:32]


class Sarvam:
    def __init__(self, api_key: str | None = None, http: httpx.Client | None = None, cache_dir: str | Path | None = None):
        self.api_key = api_key if api_key is not None else os.getenv("SARVAM_API_KEY", "")
        self.http = http or httpx.Client(timeout=30, transport=httpx.HTTPTransport(retries=2))
        self.cache = Path(cache_dir or os.getenv("SARVAM_CACHE_DIR") or "data/sarvam_cache")
        self._tr = None  # translation cache, loaded lazily
        self.exhausted = False  # free credits used up: stop calling, cache only, text replies

    @property
    def enabled(self) -> bool:
        return bool(self.api_key) and not self.exhausted

    def _out_of_credits(self, r: httpx.Response) -> bool:
        """402, or 403/429 that mentions credits/quota. Plain rate limits (429 without those words) are temporary."""
        if r.status_code == 402:
            return True
        return r.status_code in (403, 429) and any(w in r.text.lower() for w in ("credit", "quota", "balance", "insufficient"))

    def _post(self, path: str, what: str, **kw) -> dict | None:
        if not self.enabled:
            return None
        try:
            r = self.http.post(f"{BASE}{path}", headers={"api-subscription-key": self.api_key}, **kw)
        except httpx.HTTPError as e:
            log.warning("sarvam %s failed: %s", what, type(e).__name__)
            return None
        if r.status_code != 200:
            if self._out_of_credits(r):
                self.exhausted = True
                log.error("sarvam: free credits used up (%s). Speech off until restart; replies go as text.",
                          r.status_code)
            else:
                log.warning("sarvam %s refused: %s %s", what, r.status_code, r.text[:300])
            return None
        try:
            return r.json()
        except ValueError:
            log.warning("sarvam %s: reply was not JSON", what)
            return None

    # ---- speech to text -------------------------------------------------------------------------------------------
    def stt(self, audio: bytes, lang: str, filename: str = "voice.ogg") -> str | None:
        """Transcript in the speaker's language (Telegram OGG/Opus is accepted as-is)."""
        log.info("sarvam stt %s, %d bytes", lang, len(audio))
        body = self._post("/speech-to-text", "stt",
                          files={"file": (filename, audio, "audio/ogg")},
                          data={"model": STT_MODEL, "mode": "transcribe", "language_code": BCP47.get(lang, "unknown")})
        text = ((body or {}).get("transcript") or "").strip()
        return text or None

    # ---- translation ----------------------------------------------------------------------------------------------
    def _tr_file(self) -> Path:
        return self.cache / "translations.json"

    def _tr_cache(self) -> dict:
        if self._tr is None:
            try:
                self._tr = json.loads(self._tr_file().read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._tr = {}
        return self._tr

    def _tr_save(self) -> None:
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
            self._tr_file().write_text(json.dumps(self._tr, ensure_ascii=False, indent=0), encoding="utf-8")
        except OSError as e:
            log.warning("sarvam cache write failed: %s", e)

    def _translate_one(self, text: str, src: str, tgt: str) -> str | None:
        k = _key("tr", TRANSLATE_MODEL, TRANSLATE_MODE, src, tgt, text)
        cache = self._tr_cache()
        if k in cache:
            return cache[k]
        log.info("sarvam translate %s->%s, %d chars", src, tgt, len(text))
        body = self._post("/translate", "translate", json={
            "input": text, "source_language_code": BCP47[src], "target_language_code": BCP47[tgt],
            "model": TRANSLATE_MODEL, "mode": TRANSLATE_MODE, "numerals_format": "international"})
        out = ((body or {}).get("translated_text") or "").strip()
        if not out:
            return None
        if src == "en" and not faithful(text, out):
            log.warning("translation changed the meaning (%s); not cached, retrying once", text[:60])
            body = self._post("/translate", "translate", json={
                "input": text, "source_language_code": BCP47[src], "target_language_code": BCP47[tgt],
                "model": TRANSLATE_MODEL, "mode": TRANSLATE_MODE, "numerals_format": "international"})
            out = ((body or {}).get("translated_text") or "").strip()
            if not out or not faithful(text, out):
                return None  # caller falls back to English; a wrong translation is never cached
        cache[k] = out
        self._tr_save()
        return out

    def translate(self, text: str, src: str, tgt: str) -> str | None:
        """Line-aware chunks under the model limit; any failed chunk fails the whole text (no half translations)."""
        if not text.strip() or src == tgt:
            return text
        if src not in BCP47 or tgt not in BCP47 or not self.api_key:
            return None  # with credits used up, cached lines still translate; new ones fail in _post
        out = []
        for chunk in _chunks(text):
            if not chunk.strip():
                out.append(chunk)
                continue
            t = self._translate_one(chunk, src, tgt)
            if t is None:
                return None
            out.append(t)
        return "\n".join(out)

    # ---- text to speech -------------------------------------------------------------------------------------------
    def tts(self, text: str, lang: str) -> bytes | None:
        """OGG/Opus voice-note bytes for Telegram sendVoice, cached by text."""
        if not self.api_key or not text.strip() or len(text) > MAX_TTS_CHARS or lang not in BCP47:
            return None
        path = self.cache / "tts" / f"{_key('tts', TTS_MODEL, TTS_SPEAKER, lang, text)}.ogg"
        if path.exists():
            return path.read_bytes()
        log.info("sarvam tts %s, %d chars", lang, len(text))
        body = self._post("/text-to-speech", "tts", json={
            "text": text, "language_code": BCP47[lang], "model": TTS_MODEL, "speaker": TTS_SPEAKER,
            "output_audio_codec": "opus", "speech_sample_rate": TTS_RATE})
        try:
            audio = base64.b64decode(((body or {}).get("audios") or [""])[0])
        except ValueError:
            audio = b""
        if not audio:
            return None
        audio = _as_ogg_opus(audio)
        if audio is None:
            return None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(audio)
        except OSError as e:
            log.warning("sarvam cache write failed: %s", e)
        return audio


def _chunks(text: str, limit: int = CHUNK) -> list[str]:
    """Split on lines; a single over-long line is split on sentence ends, then hard-cut."""
    out = []
    for line in text.split("\n"):
        while len(line) > limit:
            cut = max(line.rfind(". ", 0, limit), line.rfind("? ", 0, limit))
            cut = cut + 1 if cut > 0 else limit
            out.append(line[:cut].strip())
            line = line[cut:].strip()
        out.append(line)
    return out


def _as_ogg_opus(audio: bytes) -> bytes | None:
    """Telegram voice notes must be OGG/Opus. Pass OGG through; convert anything else with ffmpeg if present."""
    if audio[:4] == b"OggS":
        return audio
    ff = shutil.which("ffmpeg")
    if not ff:
        log.warning("sarvam tts returned non-OGG audio and ffmpeg is not installed")
        return None
    try:
        r = subprocess.run([ff, "-loglevel", "error", "-i", "pipe:0", "-c:a", "libopus", "-ar", "48000", "-ac", "1",
                            "-f", "ogg", "pipe:1"], input=audio, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("ffmpeg failed: %s", e)
        return None
    return r.stdout if r.returncode == 0 and r.stdout[:4] == b"OggS" else None


_MONEY_EN = re.compile(r"₹|\brs\.?\b|rupee", re.I)
_MONEY_OUT = re.compile(r"₹|\brs\.?\b|rupee|ರೂಪಾಯಿ|ರೂ\.|रुपय|रुपए|रू\.", re.I)
_KURTA_EN = re.compile(r"kurta", re.I)
_KURTA_OUT = re.compile(r"kurta|kurt|ಕುರ್ತ|कुर्त", re.I)


def faithful(english: str, translated: str) -> bool:
    """Beyond numbers: the translator once turned "10 cotton kurtas finished" into "10 rupees finished".
    Reject a translation that invents money words, or drops the product word the English had."""
    if not numbers_kept(english, translated):
        return False
    if _MONEY_OUT.search(translated) and not _MONEY_EN.search(english):
        return False
    if _KURTA_EN.search(english) and not _KURTA_OUT.search(translated):
        return False
    return True


_NUM = re.compile(r"\d[\d,]*")


def numbers(text: str) -> set[str]:
    """Digit runs with grouping commas removed: "₹3,600 (40 × ₹90)" -> {"3600", "40", "90"}."""
    return {m.replace(",", "") for m in _NUM.findall(text)}


def numbers_kept(english: str, translated: str) -> bool:
    """True if every number in the English text appears in the translation (money safety guard)."""
    return numbers(english) <= numbers(translated)
