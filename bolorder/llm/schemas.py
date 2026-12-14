"""Structured outputs every LLM step must return (working code, tested)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Intent = Literal["order", "reorder", "question", "other"]


class RawLine(BaseModel):
    mention: str = Field(min_length=1, description="product words exactly as spoken")
    qty: float | None = Field(default=None, gt=0)
    spoken_unit: str | None = None


class UnderstandResult(BaseModel):
    """Output of the `understand` node."""

    intent: Intent
    lines: list[RawLine] = []
    question: str | None = None
    delivery_hint: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> UnderstandResult:
        if self.intent == "order" and not self.lines:
            raise ValueError("intent 'order' needs at least one line")
        if self.intent == "question" and not self.question:
            raise ValueError("intent 'question' needs the question text")
        return self


class Candidate(BaseModel):
    sku: str
    score: float = Field(ge=0, le=1)
    matched_alias: str
    method: Literal["bm25", "embedding", "fuzzy", "alias", "fused"]


class ChooserResult(BaseModel):
    """Output of the LLM chooser in the `resolve` node."""

    sku: str | None = None
    unsure: bool
    reason: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> ChooserResult:
        if not self.unsure and not self.sku:
            raise ValueError("a confident choice needs a sku")
        if self.unsure and not self.reason:
            raise ValueError("an unsure choice needs a reason")
        return self
