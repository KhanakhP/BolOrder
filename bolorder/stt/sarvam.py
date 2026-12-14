"""STT adapter: Sarvam speech-to-text (saaras). Needs SARVAM_API_KEY."""

from __future__ import annotations

import os
import time

from bolorder.stt.base import Transcript

LANG_CODES = {"hi": "hi-IN", "gu": "gu-IN", "en": "en-IN", "hi-en": "hi-IN", "gu-en": "gu-IN"}


class SarvamSTT:
    name = "sarvam"

    def __init__(self, model: str | None = None, client=None) -> None:
        self.model = model or os.getenv("SARVAM_STT_MODEL", "saaras:v3")
        self._client = client

    @property
    def client(self):
        if self._client is None:
            from sarvamai import SarvamAI

            self._client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
        return self._client

    def transcribe(self, wav_path: str, language: str) -> Transcript:
        t0 = time.perf_counter()
        mode = "codemix" if language in ("hi-en", "gu-en") else "transcribe"
        with open(wav_path, "rb") as f:
            resp = self.client.speech_to_text.transcribe(
                file=f, model=self.model, mode=mode,
                language_code=LANG_CODES.get(language, "unknown"))
        return Transcript(text=(resp.transcript or "").strip(), language=language,
                          confidence=None, engine=self.name, seconds=time.perf_counter() - t0)
