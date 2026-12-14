"""Speech-to-text adapters behind one interface."""

from bolorder.stt.base import STTEngine, Transcript


def get_engine(name: str) -> STTEngine:
    if name == "indicconformer":
        from bolorder.stt.indicconformer import IndicConformerSTT

        return IndicConformerSTT()
    if name == "groq_whisper":
        from bolorder.stt.groq_whisper import GroqWhisperSTT

        return GroqWhisperSTT()
    if name == "sarvam":
        from bolorder.stt.sarvam import SarvamSTT

        return SarvamSTT()
    raise ValueError(f"unknown STT engine {name!r}")


__all__ = ["STTEngine", "Transcript", "get_engine"]
