"""LLM calls through LiteLLM: JSON replies validated with Pydantic, one repair retry, and
fallback to the next model on API errors (rate limits, outages).

Models come from LLM_MODELS (comma separated, LiteLLM names). Default: gpt-oss-120b on
Groq, then gpt-oss-20b on Groq. Add a Gemini fallback with GEMINI_MODEL=<model id from
Google AI Studio>, which appends "gemini/<id>".
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
DEFAULT_MODELS = ["groq/openai/gpt-oss-120b", "groq/openai/gpt-oss-20b"]


class LLMError(RuntimeError):
    pass


def default_models() -> list[str]:
    models = [m.strip() for m in os.getenv("LLM_MODELS", "").split(",") if m.strip()] \
        or list(DEFAULT_MODELS)
    gemini = os.getenv("GEMINI_MODEL", "").strip()
    if gemini:
        models.append(gemini if gemini.startswith("gemini/") else f"gemini/{gemini}")
    return models


def parse_json(text: str) -> dict:
    """Accept plain JSON, JSON in ```fences```, or JSON surrounded by stray text."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start:end + 1])
        raise


def rate_limit_wait(error: Exception, default: float = 5.0) -> float | None:
    """Seconds to wait if `error` is a rate limit (HTTP 429), else None. Uses the provider's
    "try again in 1.65s" / "in 7m12s" hint when present."""
    name = type(error).__name__
    status = getattr(error, "status_code", None)
    if "RateLimit" not in name and status != 429:
        return None
    m = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", str(error))
    if not m:
        return default
    return int(m.group(1) or 0) * 60 + float(m.group(2)) + 0.5


class LLMClient:
    def __init__(self, models: list[str] | None = None, completion: Callable | None = None,
                 temperature: float = 0.0, timeout: float = 30.0,
                 cache_dir: str | None = None, rate_limit_retries: int = 4,
                 max_wait_s: float = 20.0,
                 sleep: Callable[[float], None] | None = None) -> None:
        import time

        self.models = models or default_models()
        self._completion = completion
        self.rate_limit_retries = rate_limit_retries
        self.max_wait_s = max_wait_s
        self._sleep = sleep or time.sleep
        self.temperature = temperature
        self.timeout = timeout
        cache_dir = cache_dir or os.getenv("LLM_CACHE_DIR")
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.usage = {"calls": 0, "cached": 0, "prompt_tokens": 0, "completion_tokens": 0,
                      "fallbacks": 0}

    def _call(self, model: str, messages: list[dict], json_mode: bool):
        """Cached when LLM_CACHE_DIR is set, so evaluation reruns cost no tokens."""
        if self.cache_dir is None:
            return self._call_api(model, messages, json_mode)
        key = hashlib.sha256(json.dumps([model, messages, json_mode, self.temperature],
                                        ensure_ascii=False).encode()).hexdigest()
        path = self.cache_dir / f"{key}.txt"
        if path.exists():
            self.usage["cached"] += 1
            return path.read_text(encoding="utf-8")
        text = self._call_api(model, messages, json_mode)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return text

    def _call_api(self, model: str, messages: list[dict], json_mode: bool):
        """Waits and retries on short rate limits (Groq's free tier allows 8,000 tokens a
        minute on gpt-oss-120b). A long wait (the daily token limit is used up) or any other
        error goes straight back to complete_json, which falls back to the next model."""
        for attempt in range(self.rate_limit_retries + 1):
            try:
                return self._call_once(model, messages, json_mode)
            except Exception as e:
                wait = rate_limit_wait(e)
                if wait is None or wait > self.max_wait_s or attempt == self.rate_limit_retries:
                    raise
                self.usage["rate_limit_waits"] = self.usage.get("rate_limit_waits", 0) + 1
                log.info("rate limited on %s, waiting %.1fs", model, wait)
                self._sleep(wait)
        raise AssertionError("unreachable")

    def _call_once(self, model: str, messages: list[dict], json_mode: bool):
        if self._completion is None:
            import litellm

            if os.getenv("LANGFUSE_PUBLIC_KEY") and "langfuse_otel" not in (
                    litellm.callbacks or []):
                litellm.callbacks = [*(litellm.callbacks or []), "langfuse_otel"]
            self._completion = litellm.completion
        kwargs = {"model": model, "messages": messages, "temperature": self.temperature,
                  "timeout": self.timeout}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = self._completion(**kwargs)
        self.usage["calls"] += 1
        usage = getattr(resp, "usage", None)
        if usage is not None:
            self.usage["prompt_tokens"] += getattr(usage, "prompt_tokens", 0) or 0
            self.usage["completion_tokens"] += getattr(usage, "completion_tokens", 0) or 0
        return resp.choices[0].message.content or ""

    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        last_error: Exception | None = None
        for i, model in enumerate(self.models):
            if i:
                self.usage["fallbacks"] += 1
            messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
            for _attempt in range(2):
                try:
                    text = self._call(model, messages, json_mode=True)
                except Exception as e:  # API problems: move on to the next model
                    log.warning("LLM %s failed: %s", model, e)
                    last_error = e
                    break
                try:
                    return schema.model_validate(parse_json(text))
                except (ValidationError, ValueError) as e:
                    last_error = e
                    messages = messages + [
                        {"role": "assistant", "content": text},
                        {"role": "user", "content": f"That reply was invalid: {e}. "
                                                    "Reply again with corrected JSON only."},
                    ]
        raise LLMError(f"all models failed; last error: {last_error}")

    def complete_text(self, system: str, user: str) -> str:
        last_error: Exception | None = None
        for model in self.models:
            try:
                return self._call(model, [{"role": "system", "content": system},
                                          {"role": "user", "content": user}], json_mode=False)
            except Exception as e:
                last_error = e
        raise LLMError(f"all models failed; last error: {last_error}")
