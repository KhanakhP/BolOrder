"""Common TTS interface: text in, path to an OGG/Opus file out (Telegram voice format)."""

from __future__ import annotations

from typing import Protocol


class TTSEngine(Protocol):
    name: str

    def speak(self, text: str, language: str, out_path: str | None = None) -> str: ...
