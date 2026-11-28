"""Telegram Bot API over plain httpx (no SDK). Long polling; private chats, so chat id == user id."""
import logging

import httpx

log = logging.getLogger("sakhisutra.channel")
POLL_S = 30


class Telegram:
    def __init__(self, token: str, http: httpx.Client | None = None):
        self.base = f"https://api.telegram.org/bot{token}"
        self.http = http or httpx.Client(timeout=POLL_S + 10)

    def call(self, method: str, **params):
        """The API result, or None on any network/API error. Never raises; never logs the URL (it holds the token)."""
        try:
            body = self.http.post(f"{self.base}/{method}", json=params).json()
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
