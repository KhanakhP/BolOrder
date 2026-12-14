"""Text-to-speech adapters behind one interface: speak(text, language) -> OGG/Opus path."""


def get_engine(name: str):
    if name == "kokoro":
        from bolorder.tts.kokoro import KokoroTTS

        return KokoroTTS()
    if name == "sarvam":
        from bolorder.tts.sarvam import SarvamTTS

        return SarvamTTS()
    raise ValueError(f"unknown TTS engine {name!r}")
