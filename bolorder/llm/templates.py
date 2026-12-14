"""Load prompt templates from bolorder/llm/prompts/*.md. Placeholders use $name."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from string import Template

PROMPT_DIR = Path(__file__).with_name("prompts")


@cache
def _raw(name: str) -> str:
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")


def render(name: str, **values) -> tuple[str, str]:
    """Return (system, user). A prompt file holds '## system' and '## user' sections."""
    text = Template(_raw(name)).safe_substitute(**{k: str(v) for k, v in values.items()})
    system, _, user = text.partition("## user")
    return system.replace("## system", "", 1).strip(), user.strip()
