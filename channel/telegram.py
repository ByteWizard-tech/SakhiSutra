"""Telegram Bot API over plain httpx (no SDK). Long polling; private chats, so chat id == user id."""
import logging
import time

import httpx

log = logging.getLogger("sakhisutra.channel")
POLL_S = 30
SEND_TRIES = 3  # weak network: a message she should get is retried (1 s, then 2 s); polling just polls again


class Telegram:
    def __init__(self, token: str, http: httpx.Client | None = None):
        self.base = f"https://api.telegram.org/bot{token}"
        self.http = http or httpx.Client(timeout=POLL_S + 10, transport=httpx.HTTPTransport(retries=2))
        self.sleep = time.sleep

    def _post(self, method: str, **kw):
        """Response JSON; send* methods retry on network errors and 5xx/429. Raises the last error."""
        tries = SEND_TRIES if method.startswith("send") else 1
        for n in range(1, tries + 1):
            try:
                r = self.http.post(f"{self.base}/{method}", **kw)
                if r.status_code >= 500 or r.status_code == 429:
                    raise httpx.HTTPStatusError(str(r.status_code), request=r.request, response=r)
                return r.json()
            except httpx.HTTPError as e:
                if n == tries:
                    if isinstance(e, httpx.HTTPStatusError):
                        return e.response.json()
                    raise
                log.warning("telegram %s failed (%s), retry %d", method, type(e).__name__, n)
                self.sleep(n)

    def call(self, method: str, **params):
        """The API result, or None on any network/API error. Never raises; never logs the URL (it holds the token)."""
        try:
            body = self._post(method, json=params)
        except (httpx.HTTPError, ValueError) as e:
            log.warning("telegram %s failed: %s", method, type(e).__name__)
            return None
        if not body.get("ok"):
            log.warning("telegram %s refused: %s", method, body.get("description"))
            return None
        return body["result"]

    def updates(self, offset: int | None):
        """New updates (long poll), [] if none, None on a network error."""
        return self.call("getUpdates", offset=offset, timeout=POLL_S, allowed_updates=["message", "callback_query"])

    def send(self, chat_id: int, text: str, buttons=()):
        """buttons: [(label, callback_data)], shown as one row of inline buttons."""
        extra = {"reply_markup": {"inline_keyboard": [[{"text": l, "callback_data": v} for l, v in buttons]]}} \
            if buttons else {}
        return self.call("sendMessage", chat_id=chat_id, text=text, **extra)

    def answer(self, callback_id: str):
        """Stops the spinner on a tapped button."""
        return self.call("answerCallbackQuery", callback_query_id=callback_id)

    def action(self, chat_id: int, action: str = "typing"):
        """'typing' / 'record_voice' indicator while speech calls run."""
        return self.call("sendChatAction", chat_id=chat_id, action=action)

    def file_bytes(self, file_id: str) -> bytes | None:
        """Download a file she sent (voice note, photo). None on error. The download URL holds the token: never log it."""
        info = self.call("getFile", file_id=file_id)
        if not info or not info.get("file_path"):
            return None
        try:
            r = self.http.get(f"{self.base.replace('/bot', '/file/bot', 1)}/{info['file_path']}")
        except httpx.HTTPError as e:
            log.warning("telegram file download failed: %s", type(e).__name__)
            return None
        if r.status_code != 200:
            log.warning("telegram file download refused: %s", r.status_code)
            return None
        return r.content

    def send_voice(self, chat_id: int, ogg: bytes):
        """Send OGG/Opus bytes as a voice note (multipart upload)."""
        try:
            body = self._post("sendVoice", data={"chat_id": str(chat_id)},
                              files={"voice": ("reply.ogg", ogg, "audio/ogg")})
        except (httpx.HTTPError, ValueError) as e:
            log.warning("telegram sendVoice failed: %s", type(e).__name__)
            return None
        if not body.get("ok"):
            log.warning("telegram sendVoice refused: %s", body.get("description"))
            return None
        return body["result"]
