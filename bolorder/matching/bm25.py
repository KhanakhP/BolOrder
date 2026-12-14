"""BM25 over each product's names and aliases. Scores are divided by the top score (0..1)."""

from __future__ import annotations

from rank_bm25 import BM25Okapi


class BM25Retriever:
    name = "bm25"

    def __init__(self, docs: dict[str, list[str]]) -> None:
        self.skus = list(docs)
        corpus = [" ".join(docs[s]).split() for s in self.skus]
        self.bm25 = BM25Okapi(corpus)

    def search(self, query: str, k: int = 20) -> list[tuple[str, float]]:
        tokens = query.split()
        if not tokens:
            return []
        scores = self.bm25.get_scores(tokens)
        top = max(scores) if len(scores) else 0
        if top <= 0:
            return []
        ranked = sorted(zip(self.skus, scores, strict=True), key=lambda x: (-x[1], x[0]))[:k]
        return [(s, float(v / top)) for s, v in ranked if v > 0]
