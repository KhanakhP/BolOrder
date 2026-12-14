"""Choose the next step from the issue list (code, not LLM).

Starting thresholds, calibrated on hand-written mentions against the mock catalog (the
spec's 0.80 / 0.15 assumed a wider score spread). Tune them on the 40 dev notes only. They can be
overridden with environment variables of the same name (used by the threshold sweep).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

MATCH_MIN_SCORE = float(os.getenv("MATCH_MIN_SCORE", "0.85"))
MATCH_MIN_MARGIN = float(os.getenv("MATCH_MIN_MARGIN", "0.06"))
MAX_CLARIFY_ROUNDS = int(os.getenv("MAX_CLARIFY_ROUNDS", "2"))
LARGE_ORDER_FACTOR = float(os.getenv("LARGE_ORDER_FACTOR", "3.0"))

RETAILER_ISSUES = {"unsure_match", "missing_qty", "short_stock"}
OWNER_ISSUES = {"over_credit", "large_order"}
REPEAT_ISSUES = {"low_stt_confidence", "nothing_understood"}


def match_thresholds() -> tuple[float, float]:
    """(min score, min margin), read at call time so a sweep can change them per run."""
    return (float(os.getenv("MATCH_MIN_SCORE", str(MATCH_MIN_SCORE))),
            float(os.getenv("MATCH_MIN_MARGIN", str(MATCH_MIN_MARGIN))))


class Route(StrEnum):
    ASK_REPEAT = "ask_repeat"
    CLARIFY = "clarify"
    OWNER_APPROVAL = "owner_approval"
    READ_BACK = "read_back"
    ANSWER_QUESTION = "answer_question"


@dataclass
class Issue:
    kind: Literal["low_stt_confidence", "nothing_understood", "unsure_match", "missing_qty",
                  "short_stock", "over_credit", "large_order"]
    line_index: int | None = None
    detail: str = ""


def route(issues: list[Issue], clarify_rounds_used: int, is_question: bool) -> Route:
    kinds = {i.kind for i in issues}
    if is_question:
        return Route.ANSWER_QUESTION
    if kinds & REPEAT_ISSUES:
        return Route.OWNER_APPROVAL if clarify_rounds_used >= MAX_CLARIFY_ROUNDS \
            else Route.ASK_REPEAT
    if kinds & RETAILER_ISSUES:
        return Route.OWNER_APPROVAL if clarify_rounds_used >= MAX_CLARIFY_ROUNDS \
            else Route.CLARIFY
    if kinds & OWNER_ISSUES:
        return Route.OWNER_APPROVAL
    return Route.READ_BACK
