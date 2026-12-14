"""Deterministic stand-ins for the LLM, speech and clock used by the flow tests."""

from __future__ import annotations

from datetime import date

from bolorder.llm.client import LLMError
from bolorder.llm.schemas import ChooserResult, UnderstandResult


class ScriptedLLM:
    """understand: looks the latest message up in `script` (lowercased).
    chooser: always unsure, so ambiguity is settled with the retailer.
    reply / answer: returns the facts unchanged, or `rewrite(facts)` for replies when given
    (to imitate the reply writer changing the wording or the numbers)."""

    def __init__(self, script: dict[str, dict], fail_replies: bool = False,
                 rewrite=None) -> None:
        self.script = {k.lower(): v for k, v in script.items()}
        self.fail_replies = fail_replies
        self.rewrite = rewrite
        self.calls: list[str] = []

    def complete_json(self, system: str, user: str, schema):
        if schema is UnderstandResult:
            message = user.split("Message:", 1)[1].strip().lower()
            self.calls.append(f"understand:{message}")
            if message not in self.script:
                raise LLMError(f"no script for {message!r}")
            return UnderstandResult.model_validate(self.script[message])
        if schema is ChooserResult:
            self.calls.append("chooser")
            return ChooserResult(unsure=True, reason="size not said")
        if self.fail_replies:
            raise LLMError("reply writer down")
        self.calls.append(schema.__name__)
        facts = user.split("Facts:", 1)[-1].split("Excerpts:", 1)[-1].strip()
        if self.rewrite and schema.__name__ == "_Reply":
            facts = self.rewrite(facts)
        return schema.model_validate({"text": facts, "sources": [], "found": True})


def order(*lines, intent="order", hint=None):
    return {"intent": intent, "delivery_hint": hint,
            "lines": [{"mention": m, "qty": q, "spoken_unit": u} for m, q, u in lines]}


TODAY = date(2026, 12, 9)
