"""Spike 002: Bhashini over plain httpx. Throwaway.

  python channel/spikes/002-bhashini-voice/spike.py config
  python channel/spikes/002-bhashini-voice/spike.py tts "Lakshmi, 40 kurtas for you."   -> out_tts.wav (en->kn + TTS)
  python channel/spikes/002-bhashini-voice/spike.py asr voice.ogg                       -> kn ASR -> en, tries ogg/wav/flac
  python channel/spikes/002-bhashini-voice/spike.py roundtrip                           -> tts, convert to Telegram-style ogg/opus, asr it

Needs BHASHINI_USER_ID and BHASHINI_API_KEY in .env. BHASHINI_PIPELINE_ID overrides the default.
"""
import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()
HERE = Path(__file__).parent
CONFIG_URL = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
# MeitY pipeline id as used in public examples; NOT in the gitbook docs -> this spike verifies it.
PIPELINE_ID = os.getenv("BHASHINI_PIPELINE_ID") or "64392f96daac500b55c543cd"
LANG = os.getenv("CHANNEL_DEFAULT_LANG") or "kn"


def config(tasks):
    """tasks: [("asr", {"sourceLanguage": "kn"}), ...] -> (url, auth_header, [serviceId per task])."""
    user, key = os.getenv("BHASHINI_USER_ID"), os.getenv("BHASHINI_API_KEY")
    if not (user and key):
        sys.exit("Set BHASHINI_USER_ID and BHASHINI_API_KEY in .env")
    body = {"pipelineTasks": [{"taskType": t, "config": {"language": lang}} for t, lang in tasks],
            "pipelineRequestConfig": {"pipelineId": PIPELINE_ID}}
    t0 = time.time()
    r = httpx.post(CONFIG_URL, json=body, headers={"userID": user, "ulcaApiKey": key}, timeout=20)
    print(f"config {r.status_code} in {time.time() - t0:.1f}s")
    if r.status_code != 200:
        sys.exit(r.text[:500])
    data = r.json()
    ep = data["pipelineInferenceAPIEndPoint"]
    sids = [cfg["config"][0]["serviceId"] for cfg in data["pipelineResponseConfig"]]
    for (t, _), cfg in zip(tasks, data["pipelineResponseConfig"]):
        c = cfg["config"][0]
        print(f"  {t}: serviceId={c['serviceId']} voices={c.get('supportedVoices')} (options: {len(cfg['config'])})")
    return ep["callbackUrl"], {ep["inferenceApiKey"]["name"]: ep["inferenceApiKey"]["value"]}, sids


def compute(url, auth, tasks, sids, text=None, audio_b64=None):
    body = {"pipelineTasks": [{"taskType": t, "config": {**cfg, "serviceId": sid}}
                              for (t, cfg), sid in zip(tasks, sids)],
            "inputData": {"input": [{"source": text}], "audio": [{"audioContent": audio_b64}]}}
    t0 = time.time()
    r = httpx.post(url, json=body, headers=auth, timeout=60)
    print(f"compute {r.status_code} in {time.time() - t0:.1f}s")
    if r.status_code != 200:
        print("  ", r.text[:400])
        return None
    return r.json()["pipelineResponse"]


def tts(text, out=HERE / "out_tts.wav"):
    url, auth, sids = config([("translation", {"sourceLanguage": "en", "targetLanguage": LANG}),
                              ("tts", {"sourceLanguage": LANG})])
    resp = compute(url, auth, [("translation", {"language": {"sourceLanguage": "en", "targetLanguage": LANG}}),
                               ("tts", {"language": {"sourceLanguage": LANG}, "gender": "female"})], sids, text=text)
    if not resp:
        sys.exit(1)
    print("  translated:", resp[0]["output"][0]["target"])
    print("  tts config:", json.dumps(resp[1]["config"]))
    out.write_bytes(base64.b64decode(resp[1]["audio"][0]["audioContent"]))
    print("  wrote", out, out.stat().st_size, "bytes")
    return out


def ffmpeg(src, dst, *args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), *args, str(dst)], check=True)
    return dst


def asr(path):
    path = Path(path)
    url, auth, sids = config([("asr", {"sourceLanguage": LANG}),
                              ("translation", {"sourceLanguage": LANG, "targetLanguage": "en"})])
    # Each variant answers: does Bhashini take this format as-is?
    variants = [("ogg", 48000, path)]
    variants.append(("wav", 16000, ffmpeg(path, HERE / "conv.wav", "-ar", "16000", "-ac", "1")))
    variants.append(("flac", 16000, ffmpeg(path, HERE / "conv.flac", "-ar", "16000", "-ac", "1")))
    for fmt, rate, f in variants:
        print(f"\n--- {fmt} @ {rate} ({f.name}, {f.stat().st_size} bytes)")
        resp = compute(url, auth, [("asr", {"language": {"sourceLanguage": LANG}, "audioFormat": fmt, "samplingRate": rate}),
                                   ("translation", {"language": {"sourceLanguage": LANG, "targetLanguage": "en"}})],
                       sids, audio_b64=base64.b64encode(f.read_bytes()).decode())
        if resp:
            print("  transcript:", resp[0]["output"][0]["source"])
            print("  english:   ", resp[1]["output"][0]["target"])


def roundtrip():
    wav = tts("I finished 10 kurtas today.")
    # Telegram voice notes are OGG/Opus, mono, 48 kHz
    ogg = ffmpeg(wav, HERE / "telegram_like.ogg", "-c:a", "libopus", "-ar", "48000", "-ac", "1")
    asr(ogg)


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["config"]
    if cmd == "config":
        # a chain must be consistent (tts language == translation target), so the two directions are separate calls
        config([("asr", {"sourceLanguage": LANG}), ("translation", {"sourceLanguage": LANG, "targetLanguage": "en"})])
        config([("translation", {"sourceLanguage": "en", "targetLanguage": LANG}), ("tts", {"sourceLanguage": LANG})])
    elif cmd == "tts":
        tts(" ".join(args))
    elif cmd == "asr":
        asr(args[0])
    elif cmd == "roundtrip":
        roundtrip()
