"""Photo URL rule shared by Check and the seed: https only, never a Telegram file URL (it contains the bot token)."""
from urllib.parse import urlparse


def photo_url_ok(url: str | None) -> bool:
    u = urlparse(url or "")
    return u.scheme == "https" and bool(u.hostname) and not u.hostname.lower().endswith("telegram.org")
