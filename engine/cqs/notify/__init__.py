"""Notificaciones. Telegram si hay TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID; si no, solo registro.

El token nunca se escribe en logs.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request
from typing import Protocol

log = logging.getLogger("cqs.notify")


class Notifier(Protocol):
    def send(self, text: str) -> None: ...


class LogNotifier:
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, text: str) -> None:
        self.sent.append(text)
        log.info("ALERTA: %s", text)


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str) -> None:
        self._token = token
        self.chat_id = chat_id

    def __repr__(self) -> str:  # nunca exponer el token
        return f"TelegramNotifier(chat_id={self.chat_id!r})"

    def send(self, text: str) -> None:
        body = json.dumps({"chat_id": self.chat_id, "text": text[:4000]}).encode()
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self._token}/sendMessage",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(req, timeout=15).read()  # noqa: S310 (URL fija https)
        except Exception as exc:  # noqa: BLE001 - una alerta fallida no debe parar el bot
            log.warning("no se pudo enviar a Telegram: %s", type(exc).__name__)


def from_env() -> Notifier:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        return TelegramNotifier(token, chat)
    return LogNotifier()
