"""Live check of the Gemini photo comparison: python -m core.vision_check [sample_url]

Compares one sample photo with REFERENCE_PHOTO_URL through llm.judge_photo (GEMINI_MODELS fallback applies) and
prints the verdict, the model that answered and the latency. The sample URL defaults to SAMPLE_PHOTO_URL. Offline
(no key, no reference or no sample) it prints what is missing and exits 1. One call; never writes to the store.
"""
import argparse
import os
import sys
import time

from core import config, llm
from core.photos import photo_url_ok


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Live Gemini vision check")
    p.add_argument("sample_url", nargs="?", default=os.getenv("SAMPLE_PHOTO_URL", ""))
    sample, ref = p.parse_args(argv).sample_url, config.REFERENCE_PHOTO_URL
    missing = [name for name, ok in (("GEMINI_API_KEY", config.GEMINI_API_KEY), ("REFERENCE_PHOTO_URL", ref),
                                     ("sample URL (argument or SAMPLE_PHOTO_URL)", sample)) if not ok]
    if missing:
        print("Offline, nothing sent. Missing: " + ", ".join(missing))
        return 1
    bad = [name for name, url in (("REFERENCE_PHOTO_URL", ref), ("sample URL", sample)) if not photo_url_ok(url)]
    if bad:
        print("Not sent: " + ", ".join(bad) + " must be https and not an api.telegram.org file URL")
        return 1
    t0 = time.monotonic()
    verdict = llm.judge_photo(sample, ref)
    ms = round((time.monotonic() - t0) * 1000)
    if verdict is None:
        print(f"No verdict after {ms} ms (Gemini failed or busy; see the warning above). The leader would review by hand.")
        return 1
    match, reason = verdict
    print(f"{'MATCH' if match else 'DIFFERENT'}: {reason}\nmodel: {llm.last_model}\nlatency: {ms} ms")
    return 0


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    sys.exit(main())
