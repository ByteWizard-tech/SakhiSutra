"""Photo upload to Supabase Storage over plain httpx (Core alone imports supabase-py).

Core stores photo_url in the quality flag and the ledger, so it must be a public Storage URL, never a Telegram file
URL (that one contains the bot token). Never raises: no keys / error / timeout -> None, and Core then sends the photo
to the leader for review by hand (approve_photo).
"""
import logging
import os
import re

import httpx

log = logging.getLogger("sakhisutra.channel")


class Photos:
    def __init__(self, url: str | None = None, key: str | None = None, bucket: str | None = None,
                 http: httpx.Client | None = None):
        self.url = (url if url is not None else os.getenv("SUPABASE_URL", "")).rstrip("/")
        self.key = key if key is not None else os.getenv("SUPABASE_SERVICE_KEY", "")
        self.bucket = bucket if bucket is not None else os.getenv("SUPABASE_PHOTO_BUCKET", "")
        self.http = http or httpx.Client(timeout=30, transport=httpx.HTTPTransport(retries=2))

    @property
    def enabled(self) -> bool:
        return bool(self.url.startswith("https://") and self.key and self.bucket)

    def upload(self, data: bytes, path: str, content_type: str = "image/jpeg") -> str | None:
        """Upload to <bucket>/<path>; returns the public URL or None."""
        if not self.enabled or not data:
            return None
        path = re.sub(r"[^A-Za-z0-9_./-]", "_", path).lstrip("/")
        try:
            r = self.http.post(f"{self.url}/storage/v1/object/{self.bucket}/{path}", content=data,
                               headers={"apikey": self.key, "Authorization": f"Bearer {self.key}",
                                        "Content-Type": content_type, "x-upsert": "true"})
        except httpx.HTTPError as e:
            log.warning("photo upload failed: %s", type(e).__name__)
            return None
        if r.status_code not in (200, 201):
            log.warning("photo upload refused: %s %s", r.status_code, r.text[:200])
            return None
        return f"{self.url}/storage/v1/object/public/{self.bucket}/{path}"
