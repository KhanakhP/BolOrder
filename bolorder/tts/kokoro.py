"""TTS adapter: Kokoro on CPU (kokoro-onnx), Hindi and English voices.

Model files: run `python scripts/download_models.py` (saves to models/), or set
KOKORO_MODEL and KOKORO_VOICES to your own paths.
"""

from __future__ import annotations

import os
import tempfile

from bolorder.audio import to_ogg_opus, write_wav

VOICES = {"hi": ("hf_alpha", "hi"), "hi-en": ("hf_alpha", "hi"), "en": ("af_heart", "en-us")}


class KokoroTTS:
    name = "kokoro"
    _shared = None

    @property
    def model(self):
        if KokoroTTS._shared is None:
            from kokoro_onnx import Kokoro

            KokoroTTS._shared = Kokoro(os.getenv("KOKORO_MODEL", "models/kokoro-v1.0.onnx"),
                                       os.getenv("KOKORO_VOICES", "models/voices-v1.0.bin"))
        return KokoroTTS._shared

    def speak(self, text: str, language: str, out_path: str | None = None) -> str:
        if language not in VOICES:
            raise ValueError(f"Kokoro has no voice for {language!r}; use Sarvam")
        voice, lang = VOICES[language]
        samples, rate = self.model.create(text, voice=voice, lang=lang, speed=1.0)
        wav = write_wav(samples, rate, tempfile.NamedTemporaryFile(suffix=".wav",
                                                                   delete=False).name)
        return to_ogg_opus(wav, out_path)
