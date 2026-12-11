"""One process for a free host: python -m app

Core API (uvicorn) + the leader dashboard (dashboard/ at "/", API at "/api", /healthz open) + Nithin's Telegram bot
loop in a background thread. Both use the same default_store(), so with STORE=sqlite they share one SQLITE_PATH file.
No TELEGRAM_BOT_TOKEN = API and dashboard only. A crashing bot is logged and restarted; it never takes the API down.
Env: HOST (default 127.0.0.1; Docker sets 0.0.0.0), PORT (default 8000), plus everything in .env.example.
"""
import logging
import os
import threading
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from fastapi.staticfiles import StaticFiles  # noqa: E402

from core import api  # noqa: E402

log = logging.getLogger("sakhisutra.app")
DASHBOARD = Path(__file__).resolve().parent / "dashboard"
BOT_RESTART_S = 30


def build_app():
    """core.api.app with the dashboard mounted last, so /api/* and /healthz win over static files."""
    if not any(getattr(r, "name", "") == "dashboard" for r in api.app.routes):
        api.app.mount("/", StaticFiles(directory=DASHBOARD, html=True), name="dashboard")
    return api.app


def _bot_forever(run=None, sleep=time.sleep, tries=None):
    """Run the bot loop; on any crash (incl. sys.exit in bot.main) log, wait, retry. tries=None means forever."""
    if run is None:
        from channel import bot
        run = bot.main
    n = 0
    while tries is None or n < tries:
        n += 1
        try:
            run()
        except BaseException:  # SystemExit too: the bot must never stop the API
            log.exception("Telegram bot stopped; restarting in %s s", BOT_RESTART_S)
        sleep(BOT_RESTART_S)


def start_bot() -> threading.Thread | None:
    if not os.getenv("TELEGRAM_BOT_TOKEN"):
        log.warning("TELEGRAM_BOT_TOKEN empty: bot disabled, serving API and dashboard only")
        return None
    t = threading.Thread(target=_bot_forever, name="telegram-bot", daemon=True)
    t.start()
    return t


def main() -> None:
    import uvicorn
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request URLs contain the bot token
    log.info("ORCHESTRATOR=%s STORE=%s", api.config.ORCHESTRATOR, api.config.STORE)  # which intent path the demo runs
    start_bot()
    uvicorn.run(build_app(), host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")))


if __name__ == "__main__":
    main()
