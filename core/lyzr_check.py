"""Live check of the Lyzr intent adapter: python -m core.lyzr_check [--pace SECONDS]

Sends each core.llm_check phrase to Lyzr (LYZR_API_KEY + LYZR_AGENT_ID) and prints the parsed intent, or
"no usable reply". Without the keys it says what is missing and exits 1. It never fakes a result.
"""
import argparse
import json
import sys
import time

from core import config, lyzr
from core.llm_check import PHRASES


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Live Lyzr intent check")
    p.add_argument("--pace", type=float, default=0, metavar="SECONDS", help="wait between phrases")
    pace = p.parse_args(argv).pace
    missing = [k for k in ("LYZR_API_KEY", "LYZR_AGENT_ID") if not getattr(config, k)]
    if missing:
        print("Not run, nothing sent. Missing: " + ", ".join(missing))
        return 1
    bad = 0
    for i, text in enumerate(PHRASES):
        if i and pace:
            time.sleep(pace)
        t0 = time.monotonic()
        got = lyzr.parse(text)
        ms = round((time.monotonic() - t0) * 1000)
        bad += got is None
        print(f"{text!r} -> {json.dumps(got, ensure_ascii=False) if got else 'no usable reply'} ({ms} ms)")
    print(f"{len(PHRASES) - bad}/{len(PHRASES)} parsed by Lyzr")
    return 1 if bad else 0


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    sys.exit(main())
