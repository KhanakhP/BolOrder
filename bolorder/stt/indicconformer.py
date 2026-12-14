"""STT adapter: AI4Bharat IndicConformer, quantized ONNX on CPU (indic-asr-onnx).

The model downloads from Hugging Face on first use (or set INDIC_ASR_MODEL_DIR).
Mixed Hindi-English speech is decoded with the Hindi model.
"""

from __future__ import annotations

import os
import time

from bolorder.stt.base import Transcript

MODEL_LANG = {"hi": "hi", "gu": "gu", "hi-en": "hi", "gu-en": "gu", "en": "hi"}


class IndicConformerSTT:
    name = "indicconformer"
    _shared = None  # the ONNX sessions are large; load once per process

    def __init__(self, decoder: str = "ctc") -> None:
        self.decoder = decoder

    @property
    def model(self):
        if IndicConformerSTT._shared is None:
            from indic_asr_onnx import IndicTranscriber

            IndicConformerSTT._shared = IndicTranscriber(
                model_dir=os.getenv("INDIC_ASR_MODEL_DIR") or None)
        return IndicConformerSTT._shared

    def transcribe(self, wav_path: str, language: str) -> Transcript:
        t0 = time.perf_counter()
        lang = MODEL_LANG.get(language, "hi")
        fn = self.model.transcribe_rnnt if self.decoder == "rnnt" else self.model.transcribe_ctc
        text = fn(wav_path, lang)
        return Transcript(text=text.strip(), language=language, confidence=None,
                          engine=self.name, seconds=time.perf_counter() - t0)
