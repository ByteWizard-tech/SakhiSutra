"""Spike 001: Telegram Bot API over plain httpx (no python-telegram-bot). Throwaway.

  python channel/spikes/001-telegram-httpx/bot.py

Needs TELEGRAM_BOT_TOKEN in .env. In Telegram, send the bot:
  any text   -> echo with Approve / Change inline buttons (callback data "approve_quote:o_1")
  tap button -> answerCallbackQuery + "You tapped <data>"; buttons removed so a 2nd tap is visible as stale
  /join 1234 -> shows the parsed code
  /audio     -> sendAudio (WAV) and sendVoice (WAV, then OGG/Opus via ffmpeg) to see how each renders
  a voice note -> saved to voice_<id>.ogg here (feed it to spike 002: asr), duration/mime echoed
  a photo    -> saved; prints whether the file URL contains the token (it should: never give it to Core)
Ctrl+C to stop.
"""
import math
import os
import struct
import subprocess
import sys
import time
import wave
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") or sys.exit("Set TELEGRAM_BOT_TOKEN in .env")
API = f"https://api.telegram.org/bot{TOKEN}"
HERE = Path(__file__).parent
http = httpx.Client(timeout=40)


def call(method, files=None, **params):
    r = http.post(f"{API}/{method}", data=params, files=files) if files else http.post(f"{API}/{method}", json=params)
    body = r.json()
    if not body.get("ok"):
        print(f"  !! {method}: {body}")
    return body.get("result")


def send(chat, text, buttons=None):
    kb = {"reply_markup": {"inline_keyboard": [[{"text": l, "callback_data": v} for l, v in buttons]]}} if buttons else {}
    return call("sendMessage", chat_id=chat, text=text, **kb)


def download(file_id, dest):
    f = call("getFile", file_id=file_id)
    url = f"https://api.telegram.org/file/bot{TOKEN}/{f['file_path']}"
    dest.write_bytes(http.get(url).content)
    return url


def tone_wav(path, secs=1.0, hz=440, rate=16000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * hz * i / rate)))
                               for i in range(int(secs * rate))))
    return path


def on_message(m):
    chat = m["chat"]["id"]
    user = m["from"]["id"]
    print(f"msg from user {user} chat {chat} (same in private chat: {user == chat}), lang={m['from'].get('language_code')}")
    if "voice" in m:
        v = m["voice"]
        dest = HERE / f"voice_{m['message_id']}.ogg"
        download(v["file_id"], dest)
        send(chat, f"Voice saved: {v['duration']}s, {v.get('mime_type')}, {dest.stat().st_size} bytes -> {dest.name}")
    elif "photo" in m:
        p = m["photo"][-1]  # largest size is last
        dest = HERE / f"photo_{m['message_id']}.jpg"
        url = download(p["file_id"], dest)
        send(chat, f"Photo {p['width']}x{p['height']} saved. File URL contains token: {TOKEN in url}. "
                   f"Caption: {m.get('caption')!r}")
    elif (text := m.get("text", "")).startswith("/join"):
        code = text.partition(" ")[2].strip()
        send(chat, f"Join code parsed: {code!r} (valid 4 digits: {code.isdigit() and len(code) == 4})")
    elif text == "/audio":
        wav = tone_wav(HERE / "tone.wav")
        with wav.open("rb") as f:
            call("sendAudio", chat_id=chat, title="tone.wav via sendAudio", files={"audio": ("tone.wav", f, "audio/wav")})
        with wav.open("rb") as f:
            call("sendVoice", chat_id=chat, caption="WAV via sendVoice", files={"voice": ("tone.wav", f, "audio/wav")})
        ogg = HERE / "tone.ogg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "libopus", str(ogg)], check=True)
        with ogg.open("rb") as f:
            call("sendVoice", chat_id=chat, caption="OGG/Opus via sendVoice", files={"voice": ("tone.ogg", f, "audio/ogg")})
    else:
        send(chat, f"Echo: {text}", [("Approve", "approve_quote:o_1"), ("Change", "change_quote:o_1")])


def on_callback(q):
    call("answerCallbackQuery", callback_query_id=q["id"])  # stops the spinner on the button
    msg = q.get("message", {})
    if msg:
        call("editMessageReplyMarkup", chat_id=msg["chat"]["id"], message_id=msg["message_id"],
             reply_markup={"inline_keyboard": []})
    send(q["from"]["id"], f"You tapped {q['data']!r} ({len(q['data'].encode())} bytes; Telegram limit 64)")


def main():
    me = call("getMe") or sys.exit("bad token")
    print(f"Running as @{me['username']}. Message it in Telegram. Ctrl+C to stop.")
    offset = None
    while True:
        try:
            updates = call("getUpdates", offset=offset, timeout=30) or []
        except httpx.HTTPError as e:  # weak network: log and retry
            print("  network error, retrying:", e)
            time.sleep(2)
            continue
        for u in updates:
            offset = u["update_id"] + 1  # ack: Telegram won't resend this update
            if "message" in u:
                on_message(u["message"])
            elif "callback_query" in u:
                on_callback(u["callback_query"])


if __name__ == "__main__":
    main()
