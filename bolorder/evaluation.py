"""Metrics for the voice-note test set (pure functions, tested)."""

from __future__ import annotations

import statistics
from collections import Counter
from dataclasses import asdict, dataclass

from bolorder.matching.normalize import normalize
from bolorder.rules.units import to_units

# ---------------------------------------------------------------- speech


def wer(reference: str, hypothesis: str) -> float:
    """Word error rate after normalization, so Devanagari vs Latin spelling of the same
    word is not an error. Edit distance over words / words in the reference."""
    ref, hyp = normalize(reference).split(), normalize(hypothesis).split()
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, start=1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, start=1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1] / len(ref)


# ---------------------------------------------------------------- outcomes

@dataclass
class NoteResult:
    note_id: str
    category: str
    expected_action: str
    observed_action: str
    expected_lines: list[tuple[str, int]]
    observed_lines: list[tuple[str, int]]
    seconds: float = 0.0
    llm_calls: int = 0
    reply: str = ""                  # the last message the shop received
    answer_ok: bool | None = None    # questions with answer_must / answer_must_not only

    @property
    def lines_match(self) -> bool:
        return Counter(self.expected_lines) == Counter(self.observed_lines)


def check_answer(reply: str, must: list[str], must_not: list[str]) -> bool:
    """Every `must` item has one of its "|" alternatives in the reply; no `must_not` does."""
    text = reply.lower()

    def has(item: str) -> bool:
        return any(alt.strip().lower() in text for alt in item.split("|") if alt.strip())

    return all(has(m) for m in must) and not any(has(m) for m in must_not)


def observed_action(state: dict) -> str:
    """Map the first point where the flow stopped to a label action."""
    pending = state.get("pending") or {}
    kind = pending.get("kind")
    if kind == "confirm":
        return "confirm"
    if kind == "owner":
        return "owner_approval"
    if kind == "retailer_reply":
        return "ask_repeat" if state.get("last_action") == "ask_repeat" else "clarify"
    if state.get("outcome") == "answered":
        return "answer_question"
    return state.get("outcome") or "none"


def observed_lines(state: dict) -> list[tuple[str, int]]:
    return sorted((ln["quote"]["sku"], int(ln["quote"]["units"]))
                  for ln in state.get("lines", []) if "quote" in ln)


def expected_units(label, repo) -> list[tuple[str, int]]:
    out = []
    for ln in label.expected.lines:
        p = repo.product(ln.sku)
        if p is None:
            raise ValueError(f"{label.note_id}: unknown sku {ln.sku}")
        out.append((ln.sku, to_units(ln.qty, ln.unit, p.case_qty, p.pack_size, p.pack_unit,
                                     p.strip_qty)))
    return sorted(out)


@dataclass
class E2EMetrics:
    notes: int
    action_accuracy: float
    line_precision: float | None
    line_recall: float | None
    exact_order_match: float | None
    false_confirm_rate: float | None
    unnecessary_clarification_rate: float | None
    median_seconds: float | None
    answer_accuracy: float | None = None   # share of checked answers with the right facts

    def as_dict(self) -> dict:
        return asdict(self)


def summarize(results: list[NoteResult]) -> E2EMetrics:
    if not results:
        return E2EMetrics(0, 0.0, None, None, None, None, None, None)
    acc = sum(r.observed_action == r.expected_action for r in results) / len(results)

    tp = pred = gold = 0
    for r in results:
        if r.observed_lines or r.expected_lines:
            overlap = Counter(r.expected_lines) & Counter(r.observed_lines)
            tp += sum(overlap.values())
            pred += len(r.observed_lines)
            gold += len(r.expected_lines)

    should_confirm = [r for r in results if r.expected_action == "confirm"]
    exact = [r.observed_action == "confirm" and r.lines_match for r in should_confirm]
    read_back = [r for r in results if r.observed_action == "confirm"]
    false_confirms = [r for r in read_back
                      if r.expected_action != "confirm" or not r.lines_match]
    asked = [r for r in should_confirm if r.observed_action in ("clarify", "ask_repeat")]
    secs = [r.seconds for r in results if r.seconds]
    checked = [r for r in results if r.answer_ok is not None]

    def ratio(n: int, d: int) -> float | None:
        return n / d if d else None

    return E2EMetrics(
        notes=len(results), action_accuracy=acc,
        line_precision=ratio(tp, pred), line_recall=ratio(tp, gold),
        exact_order_match=ratio(sum(exact), len(should_confirm)),
        false_confirm_rate=ratio(len(false_confirms), len(read_back)),
        unnecessary_clarification_rate=ratio(len(asked), len(should_confirm)),
        median_seconds=statistics.median(secs) if secs else None,
        answer_accuracy=ratio(sum(r.answer_ok for r in checked), len(checked)),
    )


# ---------------------------------------------------------------- matching

def topk_hits(ranked_skus: list[str], gold: str, k: int) -> bool:
    return gold in ranked_skus[:k]
