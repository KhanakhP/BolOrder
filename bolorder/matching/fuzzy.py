"""String similarity against every alias, best alias per product (0..1).

Score = mean of token-set and token-sort ratios: token-set alone gives 100 whenever the
query's words are a subset of an alias, which would make short mentions look certain.
"""

from __future__ import annotations

from rapidfuzz import fuzz, process


def similarity(a: str, b: str) -> float:
    return (fuzz.token_set_ratio(a, b) + fuzz.token_sort_ratio(a, b)) / 200


class FuzzyRetriever:
    name = "fuzzy"

    def __init__(self, docs: dict[str, list[str]]) -> None:
        self.choices: list[str] = []
        self.owner: list[str] = []
        for sku, texts in docs.items():
            for t in texts:
                self.choices.append(t)
                self.owner.append(sku)

    def search(self, query: str, k: int = 20) -> list[tuple[str, float, str]]:
        """[(sku, score, matched alias)] best alias per sku, highest first."""
        if not query:
            return []
        hits = process.extract(query, self.choices, scorer=lambda a, b, **_: similarity(a, b) * 100,
                               limit=max(k * 8, 50))
        best: dict[str, tuple[float, str]] = {}
        for text, score, idx in hits:
            sku = self.owner[idx]
            if sku not in best or score > best[sku][0] * 100:
                best[sku] = (score / 100, text)
        ranked = sorted(best.items(), key=lambda x: (-x[1][0], x[0]))[:k]
        return [(sku, s, text) for sku, (s, text) in ranked]
