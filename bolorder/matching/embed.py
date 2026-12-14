"""Multilingual embeddings (full profile). Default model: intfloat/multilingual-e5-small.

Any object with .encode(list[str]) -> 2-D array works as the encoder, so tests can pass a
fake one and the lite profile can skip this module entirely.
"""

from __future__ import annotations

import numpy as np

DEFAULT_MODEL = "intfloat/multilingual-e5-small"


def load_encoder(model_name: str = DEFAULT_MODEL):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name, device="cpu")


class EmbeddingRetriever:
    name = "embedding"

    def __init__(self, docs: dict[str, list[str]], encoder) -> None:
        self.encoder = encoder
        self.owner: list[str] = []
        texts: list[str] = []
        for sku, items in docs.items():
            for t in items:
                texts.append(f"passage: {t}")
                self.owner.append(sku)
        self.matrix = self._unit(np.asarray(encoder.encode(texts), dtype=np.float32))

    @staticmethod
    def _unit(m: np.ndarray) -> np.ndarray:
        return m / np.clip(np.linalg.norm(m, axis=-1, keepdims=True), 1e-9, None)

    def search(self, query: str, k: int = 20) -> list[tuple[str, float]]:
        if not query:
            return []
        q = self._unit(np.asarray(self.encoder.encode([f"query: {query}"]), dtype=np.float32))[0]
        sims = self.matrix @ q
        best: dict[str, float] = {}
        for idx in np.argsort(-sims)[: max(k * 8, 50)]:
            sku = self.owner[int(idx)]
            best.setdefault(sku, float(sims[idx]))
        return sorted(best.items(), key=lambda x: (-x[1], x[0]))[:k]
