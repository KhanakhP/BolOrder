"""Settings and the lite/full profile switch (working code, tested)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel

Profile = Literal["full", "lite"]


class Settings(BaseModel):
    profile: Profile = "full"
    groq_api_key: str | None = None
    gemini_api_key: str | None = None
    sarvam_api_key: str | None = None
    telegram_bot_token: str | None = None
    telegram_owner_chat_id: str | None = None
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "https://cloud.langfuse.com"
    database_url: str = "sqlite:///bolorder.db"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env

        def get(key: str) -> str | None:
            value = env.get(key, "").split("#", 1)[0].strip()
            return value or None

        values = {
            "profile": get("PROFILE") or "full",
            "groq_api_key": get("GROQ_API_KEY"),
            "gemini_api_key": get("GEMINI_API_KEY"),
            "sarvam_api_key": get("SARVAM_API_KEY"),
            "telegram_bot_token": get("TELEGRAM_BOT_TOKEN"),
            "telegram_owner_chat_id": get("TELEGRAM_OWNER_CHAT_ID"),
            "langfuse_public_key": get("LANGFUSE_PUBLIC_KEY"),
            "langfuse_secret_key": get("LANGFUSE_SECRET_KEY"),
        }
        if get("LANGFUSE_HOST"):
            values["langfuse_host"] = get("LANGFUSE_HOST")
        if get("DATABASE_URL"):
            values["database_url"] = get("DATABASE_URL")
        return cls(**values)

    @property
    def use_local_embeddings(self) -> bool:
        return self.profile == "full"

    def stt_engine_for(self, language: str) -> str:
        """Default engine per language. Replace with your Day 6 benchmark winners."""
        if language.startswith("gu"):   # Whisper handles Gujarati when there is no Sarvam key
            return "sarvam" if self.sarvam_api_key else "groq_whisper"
        if self.profile == "lite" or language == "en":   # IndicConformer has no English model
            return "groq_whisper"
        return "indicconformer"

    def tts_engine_for(self, language: str) -> str:
        """Kokoro has Hindi and English voices; Gujarati always goes to Sarvam."""
        if language.startswith("gu") or self.profile == "lite":
            return "sarvam"
        return "kokoro"


def load_settings() -> Settings:
    """Read .env (if present) into the environment, then build Settings."""
    from dotenv import load_dotenv

    load_dotenv()
    return Settings.from_env()
