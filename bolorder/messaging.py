"""Outgoing messages. The graph only talks to a Messenger, so the same flow works with
Telegram, a console, or a recorder in tests."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Protocol

import httpx

log = logging.getLogger(__name__)
Buttons = list[tuple[str, str]]   # (label, callback data)


class Messenger(Protocol):
    def send(self, chat_id: str, text: str, audio_path: str | None = None,
             buttons: Buttons | None = None, document_path: str | None = None) -> None: ...


@dataclass
class Sent:
    chat_id: str
    text: str
    audio_path: str | None = None
    buttons: Buttons | None = None
    document_path: str | None = None


@dataclass
class RecordingMessenger:
    sent: list[Sent] = field(default_factory=list)

    def send(self, chat_id, text, audio_path=None, buttons=None, document_path=None) -> None:
        self.sent.append(Sent(str(chat_id), text, audio_path, buttons, document_path))

    def to(self, chat_id: str) -> list[Sent]:
        return [m for m in self.sent if m.chat_id == str(chat_id)]


class ConsoleMessenger:
    def send(self, chat_id, text, audio_path=None, buttons=None, document_path=None) -> None:
        extra = f" [voice {audio_path}]" if audio_path else ""
        extra += f" [buttons {[b[0] for b in buttons]}]" if buttons else ""
        extra += f" [file {document_path}]" if document_path else ""
        print(f"-> {chat_id}: {text}{extra}")


class TelegramMessenger:
    """Synchronous Bot API client, safe to call from the graph's worker thread."""

    def __init__(self, token: str, client: httpx.Client | None = None,
                 api: str = "https://api.telegram.org") -> None:
        self.base = f"{api}/bot{token}"
        self.client = client or httpx.Client(timeout=30)

    def _post(self, method: str, data: dict, files: dict | None = None) -> bool:
        try:
            r = self.client.post(f"{self.base}/{method}", data=data, files=files)
            ok = r.status_code == 200 and r.json().get("ok", False)
            if not ok:
                log.warning("Telegram %s failed: %s %s", method, r.status_code, r.text[:200])
            else:
                log.info("Telegram %s sent to chat %s", method, data.get("chat_id"))
            return bool(ok)
        except (httpx.HTTPError, ValueError) as e:
            log.warning("Telegram %s failed: %s", method, e)
            return False

    def send(self, chat_id, text, audio_path=None, buttons=None, document_path=None) -> None:
        data = {"chat_id": str(chat_id), "text": text}
        if buttons:
            data["reply_markup"] = json.dumps({"inline_keyboard": [
                [{"text": label, "callback_data": cb} for label, cb in buttons]]})
        self._post("sendMessage", data)
        if audio_path:
            with open(audio_path, "rb") as f:
                self._post("sendVoice", {"chat_id": str(chat_id)},
                           {"voice": ("reply.ogg", f, "audio/ogg")})
        if document_path:
            with open(document_path, "rb") as f:
                self._post("sendDocument", {"chat_id": str(chat_id)},
                           {"document": (document_path.rsplit("/", 1)[-1], f,
                                         "application/pdf")})
