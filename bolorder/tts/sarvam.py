"""TTS adapter: Sarvam Bulbul (Hindi, Gujarati, English and more). Needs SARVAM_API_KEY."""

from __future__ import annotations

import base64
import os
import tempfile

from bolorder.audio import to_ogg_opus

LANG_CODES = {"hi": "hi-IN", "gu": "gu-IN", "en": "en-IN", "hi-en": "hi-IN", "gu-en": "gu-IN"}


class SarvamTTS:
    name = "sarvam"

    def __init__(self, model: str | None = None, speaker: str | None = None, client=None):
        self.model = model or os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
        self.speaker = speaker or os.getenv("SARVAM_TTS_SPEAKER", "ishita")
        self._client = client

    @property
    def client(self):
        if self._client is None:
            from sarvamai import SarvamAI

            self._client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
        return self._client

    def speak(self, text: str, language: str, out_path: str | None = None) -> str:
        resp = self.client.text_to_speech.convert(
            text=text[:2500], language_code=LANG_CODES.get(language, "en-IN"),
            speaker=self.speaker, model=self.model, output_audio_codec="wav")
        wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
        with open(wav, "wb") as f:
            f.write(base64.b64decode(resp.audios[0]))
        return to_ogg_opus(wav, out_path)
