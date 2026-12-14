"""Combine retriever results.

`weighted` gives each product a 0..1 score that the routing thresholds can use.
`rrf` (reciprocal rank fusion) is kept for the ablation table: it ranks well but its
scores are not on a 0..1 scale, so it cannot drive "is this match certain?" decisions.
"""

from __future__ import annotations

WEIGHTS_WITH_EMBEDDINGS = {"fuzzy": 0.5, "bm25": 0.25, "embedding": 0.25}
WEIGHTS_WITHOUT = {"fuzzy": 0.6, "bm25": 0.4}


def rrf(rankings: dict[str, list[str]], k: int = 60) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranked in rankings.values():
        for rank, sku in enumerate(ranked, start=1):
            scores[sku] = scores.get(sku, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))


def embedding_to_unit(cos: float, low: float = 0.70, high: float = 0.95) -> float:
    """e5 cosine similarities sit in a narrow high band; stretch it to 0..1."""
    return min(1.0, max(0.0, (cos - low) / (high - low)))


def weighted(scores: dict[str, dict[str, float]]) -> list[tuple[str, float]]:
    """scores: method -> {sku: 0..1}. Missing scores count as 0."""
    weights = WEIGHTS_WITH_EMBEDDINGS if "embedding" in scores else WEIGHTS_WITHOUT
    skus = set().union(*(s.keys() for s in scores.values())) if scores else set()
    combined = {sku: sum(w * scores.get(m, {}).get(sku, 0.0) for m, w in weights.items())
                for sku in skus}
    return sorted(combined.items(), key=lambda x: (-x[1], x[0]))
