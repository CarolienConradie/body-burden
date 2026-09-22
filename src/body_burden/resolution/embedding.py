"""Embedding stage: nearest dictionary name by cosine similarity.

The encoder is injected, so the stage is testable without a model. The intended encoder
is a multilingual sentence-transformer (it may map "huile de tournesol" near
"helianthus annuus seed oil"). It is an optional dependency (`pip install
body-burden[embedding]`) because it pulls in PyTorch and a model download.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from body_burden.resolution.dictionary import Dictionary
from body_burden.resolution.matchers import MatcherConfig, Prediction, _entity_prediction
from body_burden.resolution.parse import candidate_keys

Encode = Callable[[Sequence[str]], np.ndarray]
DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def _unit(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)


class EmbeddingIndex:
    def __init__(
        self,
        d: Dictionary,
        encode: Encode,
        margin: float = 0.02,
        cache: Path | None = None,
        cache_key: str = "",
    ) -> None:
        pairs = d.names()
        self.names = [n for n, _ in pairs]
        self.ids = np.array([i for _, i in pairs])
        self.encode = encode
        self.margin = margin
        self.vectors = _cached_vectors(self.names, encode, cache, cache_key)

    def __call__(self, d: Dictionary, text: str, cfg: MatcherConfig) -> Prediction | None:
        keys = [
            k
            for k in candidate_keys(text)
            if cfg.embedding_min_length <= len(k) <= cfg.max_key_length
        ]
        if not keys:
            return None
        queries = _unit(np.asarray(self.encode(keys), dtype=np.float32))
        for key, q in zip(keys, queries, strict=True):
            sims = self.vectors @ q
            order = np.argsort(-sims)[:10]
            best = int(order[0])
            if sims[best] < cfg.embedding_min_cosine:
                continue
            rival = next((sims[i] for i in order[1:] if self.ids[i] != self.ids[best]), None)
            if rival is not None and sims[best] - rival < self.margin:
                continue  # two different entities equally close: abstain
            return _entity_prediction(
                d, text, "embedding", int(self.ids[best]), key, self.names[best], float(sims[best])
            )
        return None


def _cached_vectors(
    names: list[str], encode: Encode, cache: Path | None, cache_key: str
) -> np.ndarray:
    """Dictionary vectors, cached on disk under a key of (model, names). Any change to the
    dictionary or model changes the key, so a stale cache is never read."""
    if cache is None:
        return _unit(np.asarray(encode(names), dtype=np.float32))
    digest = hashlib.sha256((cache_key + "\n" + "\n".join(names)).encode()).hexdigest()[:24]
    path = cache / f"dictionary-{digest}.npy"
    if path.exists():
        cached: np.ndarray = np.load(path)
        return cached
    vectors = _unit(np.asarray(encode(names), dtype=np.float32))
    cache.mkdir(parents=True, exist_ok=True)
    np.save(path, vectors)
    return vectors


def build_stage(d: Dictionary, cfg: MatcherConfig, cache: Path | None) -> EmbeddingIndex | None:
    """The embedding stage for `cfg`, or None when disabled or when the optional
    dependency isn't installed (callers record which)."""
    if not cfg.embedding_enabled:
        return None
    try:
        encode = sentence_transformer_encoder(cfg.embedding_model)
    except ImportError:
        return None
    return EmbeddingIndex(
        d, encode, margin=cfg.embedding_margin, cache=cache, cache_key=cfg.embedding_model
    )


def sentence_transformer_encoder(model_name: str = DEFAULT_MODEL) -> Encode:  # pragma: no cover
    from sentence_transformers import SentenceTransformer  # optional dependency

    model = SentenceTransformer(model_name)

    def encode(texts: Sequence[str]) -> np.ndarray:
        return np.asarray(model.encode(list(texts), batch_size=256, show_progress_bar=False))

    return encode
