import pytest
from pydantic import ValidationError

from bolorder.config import Settings


def test_defaults_to_full_profile():
    s = Settings.from_env({})
    assert s.profile == "full"
    assert s.use_local_embeddings
    assert s.stt_engine_for("hi") == "indicconformer"
    assert s.stt_engine_for("en") == "groq_whisper"
    assert s.tts_engine_for("hi") == "kokoro"


def test_lite_profile_uses_apis_only():
    s = Settings.from_env({"PROFILE": "lite"})
    assert not s.use_local_embeddings
    assert s.stt_engine_for("hi") == "groq_whisper"
    assert s.tts_engine_for("hi") == "sarvam"


def test_gujarati_speech_goes_to_sarvam_in_both_profiles():
    key = {"SARVAM_API_KEY": "k"}
    assert Settings.from_env({"PROFILE": "full", **key}).tts_engine_for("gu") == "sarvam"
    assert Settings.from_env({"PROFILE": "lite", **key}).stt_engine_for("gu") == "sarvam"
    assert Settings.from_env({"PROFILE": "full", **key}).stt_engine_for("gu") == "sarvam"


def test_gujarati_falls_back_to_whisper_without_sarvam_key():
    assert Settings.from_env({"PROFILE": "full"}).stt_engine_for("gu") == "groq_whisper"


def test_inline_comments_and_blanks_are_ignored():
    s = Settings.from_env({"PROFILE": "lite   # comment", "GROQ_API_KEY": "  "})
    assert s.profile == "lite"
    assert s.groq_api_key is None


def test_unknown_profile_is_rejected():
    with pytest.raises(ValidationError):
        Settings.from_env({"PROFILE": "turbo"})
