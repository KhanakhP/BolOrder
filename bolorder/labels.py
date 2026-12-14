"""Schema and checks for the 60 labelled voice notes (working code, tested)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

Action = Literal["confirm", "clarify", "owner_approval", "answer_question", "ask_repeat"]
ClarifyReason = Literal["ambiguous_sku", "missing_qty", "short_stock", "unclear_audio"]
Unit = Literal["unit", "case", "dozen", "strip", "kg"]
Category = Literal[
    "clean_single", "multi_item", "aliases", "confusable", "gujarati", "mixed_language",
    "correction", "reorder", "short_stock", "over_credit", "question", "noisy",
]

# Planned notes per category (60 in total), from the build spec.
TARGET_COUNTS: dict[str, int] = {
    "clean_single": 6, "multi_item": 10, "aliases": 8, "confusable": 6, "gujarati": 8,
    "mixed_language": 6, "correction": 4, "reorder": 3, "short_stock": 3, "over_credit": 2,
    "question": 2, "noisy": 2,
}


class OrderLine(BaseModel):
    sku: str = Field(min_length=1)
    qty: float = Field(gt=0)
    unit: Unit
    mention: str | None = None   # product words as spoken; enables the matching evaluation


class Expected(BaseModel):
    action: Action
    lines: list[OrderLine] = []
    clarify_reason: ClarifyReason | None = None
    candidate_skus: list[str] = []
    delivery_hint: str | None = None
    # For questions: facts the reply must contain / must not contain. Each item lists
    # alternatives separated by "|" (any one counts), matched case-insensitively.
    answer_must: list[str] = []
    answer_must_not: list[str] = []

    @model_validator(mode="after")
    def _consistent(self) -> Expected:
        if self.action in ("confirm", "owner_approval") and not self.lines:
            raise ValueError(f"action {self.action!r} needs at least one line")
        if self.action == "clarify" and self.clarify_reason is None:
            raise ValueError("action 'clarify' needs clarify_reason")
        if self.clarify_reason == "ambiguous_sku" and len(self.candidate_skus) < 2:
            raise ValueError("ambiguous_sku needs at least two candidate_skus")
        if self.action in ("answer_question", "ask_repeat") and self.lines:
            raise ValueError(f"action {self.action!r} should not have lines")
        if (self.answer_must or self.answer_must_not) and self.action != "answer_question":
            raise ValueError("answer_must / answer_must_not are only for questions")
        return self


class VoiceNoteLabel(BaseModel):
    note_id: str = Field(pattern=r"^vn_\d{3}$")
    audio: str
    speaker: str = Field(min_length=1)
    language: Literal["hi", "gu", "en", "hi-en", "gu-en"]
    noise: Literal["quiet", "shop", "street", "tv", "other"]
    category: Category
    split: Literal["dev", "test"]
    retailer_id: str = Field(min_length=1)
    reference_transcript: str = Field(min_length=1)
    expected: Expected


def validate_dir(label_dir: str | Path) -> tuple[list[VoiceNoteLabel], list[str]]:
    """Load every *.json label. Returns (valid labels, problems)."""
    labels: list[VoiceNoteLabel] = []
    problems: list[str] = []
    seen: set[str] = set()
    for path in sorted(Path(label_dir).glob("*.json")):
        try:
            label = VoiceNoteLabel.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (ValidationError, json.JSONDecodeError) as e:
            problems.append(f"{path.name}: {e}")
            continue
        if path.stem != label.note_id:
            problems.append(f"{path.name}: file name does not match note_id {label.note_id}")
        if label.note_id in seen:
            problems.append(f"{path.name}: duplicate note_id {label.note_id}")
        seen.add(label.note_id)
        labels.append(label)
    return labels, problems


def progress(labels: list[VoiceNoteLabel]) -> dict[str, tuple[int, int]]:
    """Category -> (recorded, planned)."""
    counts = Counter(label.category for label in labels)
    return {cat: (counts.get(cat, 0), target) for cat, target in TARGET_COUNTS.items()}
