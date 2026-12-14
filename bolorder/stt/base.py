"""Common STT interface. Every engine returns a Transcript."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class Transcript:
    text: str
    language: str
    confidence: float | None   # None when the engine gives no score
    engine: str
    seconds: float              # wall-clock time taken, for the latency table


class STTEngine(Protocol):
    name: str

    def transcribe(self, wav_path: str, language: str) -> Transcript: ...
