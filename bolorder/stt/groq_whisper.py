"""STT adapter: Whisper on Groq (whisper-large-v3-turbo by default). Needs GROQ_API_KEY."""

from __future__ import annotations

import math
import os
import time
from pathlib import Path

from bolorder.stt.base import Transcript

WHISPER_LANG = {"hi": "hi", "gu": "gu", "en": "en"}  # mixed speech: let Whisper detect


class GroqWhisperSTT:
    name = "groq_whisper"

    def __init__(self, model: str | None = None, client=None) -> None:
        self.model = model or os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo")
        self._client = client

    @property
    def client(self):
        if self._client is None:
            from groq import Groq

            self._client = Groq()
        return self._client

    def transcribe(self, wav_path: str, language: str) -> Transcript:
        t0 = time.perf_counter()
        kwargs = {"model": self.model, "response_format": "verbose_json", "temperature": 0.0,
                  "file": (Path(wav_path).name, Path(wav_path).read_bytes())}
        if language in WHISPER_LANG:
            kwargs["language"] = WHISPER_LANG[language]
        resp = self.client.audio.transcriptions.create(**kwargs)
        data = resp.to_dict() if hasattr(resp, "to_dict") else dict(resp)
        segments = data.get("segments") or []
        logprobs = [s.get("avg_logprob") for s in segments if s.get("avg_logprob") is not None]
        confidence = math.exp(sum(logprobs) / len(logprobs)) if logprobs else None
        return Transcript(text=(data.get("text") or "").strip(), language=language,
                          confidence=confidence, engine=self.name,
                          seconds=time.perf_counter() - t0)
