"""ProductMatcher: one call from a spoken mention to ranked catalog candidates."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from bolorder.llm.schemas import Candidate
from bolorder.matching.bm25 import BM25Retriever
from bolorder.matching.embed import EmbeddingRetriever
from bolorder.matching.fuse import embedding_to_unit, weighted
from bolorder.matching.fuzzy import FuzzyRetriever
from bolorder.matching.normalize import normalize, phonetic, price_point, size_tokens

HISTORY_BOOST = 0.05
PHONETIC_DISCOUNT = 0.02    # a sound-alike match counts slightly less than a spelled one
ATTRIBUTE_MATCH = 0.05      # the mention's size or price point matches the product
ATTRIBUTE_CLASH = -0.15     # the mention names a different size or price point
METHODS = ("bm25", "fuzzy", "embedding", "fused")


def attribute_adjustment(query: str, product) -> float:
    """Sizes and price points are hard facts: reward agreement, punish contradiction."""
    adj = 0.0
    sizes = size_tokens(query)
    if sizes:
        own = normalize(f"{product.pack_size:g} {product.pack_unit}")
        adj += ATTRIBUTE_MATCH if own in sizes else ATTRIBUTE_CLASH
    price = price_point(query)
    if price is not None:
        adj += ATTRIBUTE_MATCH if round(product.mrp) == price else ATTRIBUTE_CLASH
    return adj


def product_texts(p) -> list[str]:
    """Normalized names and aliases for one product."""
    size = f"{p.pack_size:g}{p.pack_unit}"
    names = [f"{p.brand} {p.product} {size}", f"{p.product} {size}", f"{p.brand} {p.product}"]
    if p.variant:
        names.append(f"{p.brand} {p.variant} {size}")
    texts = [normalize(t) for t in names + p.alias_list]
    return list(dict.fromkeys(t for t in texts if t))


class ProductMatcher:
    def __init__(self, products: Iterable, learned_aliases: Iterable = (), encoder=None,
                 history: Callable[[str], set[str]] | None = None,
                 use_phonetic: bool = True) -> None:
        self.products = {p.sku: p for p in products}
        self.docs = {sku: product_texts(p) for sku, p in self.products.items()}
        self.bm25 = BM25Retriever(self.docs)
        self.fuzzy = FuzzyRetriever(self.docs)
        self.embedding = EmbeddingRetriever(self.docs, encoder) if encoder is not None else None
        # Sound-alike path: the same retrievers over phonetic keys, so Devanagari spellings of
        # English product words ("sanaphlavar oyal") still find "sunflower oil".
        self.use_phonetic = use_phonetic
        phon_docs = {sku: list(dict.fromkeys(phonetic(x) for x in texts))
                     for sku, texts in self.docs.items()}
        self.phon_bm25 = BM25Retriever(phon_docs)
        self.phon_fuzzy = FuzzyRetriever(phon_docs)
        self.history = history
        self.learned: dict[tuple[str | None, str], str] = {}
        for a in learned_aliases:
            self.add_learned(a.alias_text, a.sku, a.retailer_id)

    def add_learned(self, alias_text: str, sku: str, retailer_id: str | None = None) -> None:
        self.learned[(retailer_id, normalize(alias_text))] = sku

    def _lift_with_phonetic(self, ranked: list[tuple[str, float]], query: str,
                            k: int = 20) -> list[tuple[str, float]]:
        """Per product, the higher of the spelling score and the sound-alike score. The
        sound-alike score is discounted a little, so an exact spelling still wins ties."""
        pq = phonetic(query)
        phon = weighted({"bm25": dict(self.phon_bm25.search(pq, k)),
                         "fuzzy": {s: v for s, v, _ in self.phon_fuzzy.search(pq, k)}})
        best = dict(ranked)
        for sku, v in phon:
            best[sku] = max(best.get(sku, 0.0), v - PHONETIC_DISCOUNT)
        return sorted(best.items(), key=lambda x: (-x[1], x[0]))

    def method_scores(self, query: str, k: int = 20) -> dict[str, dict[str, float]]:
        scores = {"bm25": dict(self.bm25.search(query, k)),
                  "fuzzy": {s: v for s, v, _ in self.fuzzy.search(query, k)}}
        if self.embedding is not None:
            scores["embedding"] = {s: embedding_to_unit(v)
                                   for s, v in self.embedding.search(query, k)}
        return scores

    def search(self, mention: str, retailer_id: str | None = None, k: int = 5,
               method: str = "fused", use_learned: bool = True) -> list[Candidate]:
        query = normalize(mention)
        if not query:
            return []
        if use_learned:
            sku = self.learned.get((retailer_id, query)) or self.learned.get((None, query))
            if sku:
                return [Candidate(sku=sku, score=1.0, matched_alias=query, method="alias")]

        scores = self.method_scores(query)
        if method == "fused":
            ranked = weighted(scores)
            if self.use_phonetic:
                ranked = self._lift_with_phonetic(ranked, query)
        elif method in scores:
            ranked = sorted(scores[method].items(), key=lambda x: (-x[1], x[0]))
        else:
            raise ValueError(f"method {method!r} is not available")

        bought = self.history(retailer_id) if (self.history and retailer_id) else set()
        adjusted = []
        for s, v in ranked:
            v += attribute_adjustment(query, self.products[s])
            if s in bought:
                v += HISTORY_BOOST
            adjusted.append((s, min(1.0, max(0.0, v))))
        ranked = sorted(adjusted, key=lambda x: (-x[1], x[0]))
        best_alias = {s: text for s, _, text in self.fuzzy.search(query, 50)}
        return [Candidate(sku=s, score=round(v, 4), matched_alias=best_alias.get(s, ""),
                          method="fused" if method == "fused" else method)
                for s, v in ranked[:k]]
