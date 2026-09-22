"""The staged matcher: exact -> synonym -> fuzzy -> embedding.

Each stage sees only strings the earlier stages left unresolved and tries the string's
candidate readings in order (whole string, outside parentheses, inside, slash parts).
Every stage may abstain; a wrong answer costs precision, an abstention only recall.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Protocol

from rapidfuzz import fuzz, process

from body_burden.resolution.dictionary import CAS_TOKEN, Dictionary
from body_burden.resolution.parse import candidate_keys

STAGES = ("exact", "synonym", "fuzzy", "embedding")


@dataclass(frozen=True)
class Prediction:
    normalised_text: str
    stage: str | None  # None = abstained
    substance_id: int | None = None
    inci: str | None = None
    entity_class: str | None = None
    matched_key: str | None = None
    matched_name: str | None = None
    score: float | None = None
    dtxsid: str | None = None  # set by the PubChem route, or later by the identity layer
    note: str | None = None


@dataclass(frozen=True)
class MatcherConfig:
    fuzzy_min_score: float = 92.0
    fuzzy_min_length: int = 6
    fuzzy_margin: float = 1.0  # best must beat the best *different* entity by this much
    embedding_enabled: bool = True
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_min_cosine: float = 0.90
    embedding_margin: float = 0.02
    embedding_min_length: int = 4
    max_key_length: int = 80  # longer keys are sentences, not ingredient names
    pubchem_enabled: bool = True
    # PubChem costs ~2 requests per name at <=5 req/s. Only strings used by at least this
    # many products are sent; one-off tail strings are mostly OCR junk and marketing text.
    pubchem_min_products: int = 2


class PubChemLike(Protocol):
    def identity(self, name: str) -> dict[str, Any]: ...


class Encoder(Protocol):
    def __call__(self, texts: Sequence[str]) -> object: ...


def _entity_prediction(
    d: Dictionary, text: str, stage: str, sid: int, key: str, name: str, score: float | None = None
) -> Prediction:
    e = d.entities[sid]
    return Prediction(text, stage, sid, e.inci, e.entity_class, key, name, score)


def exact_stage(d: Dictionary, text: str) -> Prediction | None:
    for key in candidate_keys(text):
        sid, _ = d.lookup(d.exact, key)
        if sid is not None:
            return _entity_prediction(d, text, "exact", sid, key, key)
    return None


def synonym_stage(
    d: Dictionary, text: str, pubchem: PubChemLike | None, cfg: MatcherConfig, n_products: int = 1
) -> Prediction | None:
    keys = [k for k in candidate_keys(text) if len(k) <= cfg.max_key_length]
    for key in keys:
        sid, _ = d.lookup(d.synonym, key)
        if sid is not None:
            return _entity_prediction(d, text, "synonym", sid, key, key)
    if not (pubchem and cfg.pubchem_enabled and n_products >= cfg.pubchem_min_products):
        return None
    # PubChem's synonym graph: name -> compound -> its CAS numbers -> a CosIng entry.
    for key in keys:
        if CAS_TOKEN.fullmatch(key) or not _plausible_name(key):
            continue
        ident = pubchem.identity(key)
        if not ident.get("cid"):
            continue
        casrns = [str(c) for c in ident.get("casrns") or []]
        sids = {s for c in casrns for s in d.by_cas.get(c, set())}
        dtxsids = [str(x) for x in ident.get("dtxsids") or []]
        dtxsid = dtxsids[0] if dtxsids else None
        if len(sids) == 1:
            p = _entity_prediction(
                d, text, "synonym", next(iter(sids)), key, f"PubChem CID {ident['cid']}"
            )
            return replace(p, dtxsid=dtxsid, note="via PubChem")
        if not sids and dtxsid:
            # A real chemical with no CosIng entry (biocides, drugs): identity without INCI.
            return Prediction(
                text,
                "synonym",
                None,
                None,
                "defined_chemical",
                key,
                f"PubChem CID {ident['cid']}",
                None,
                dtxsid,
                "via PubChem, no INCI",
            )
    return None


_NAME_CHARS = re.compile(r"^[a-z0-9 ,()'/.+\[\]-]+$")


def _plausible_name(key: str) -> bool:
    """Only send PubChem things that could be a chemical name: at least 4 characters,
    letters present, at most 6 words, and no sentence punctuation or other scripts."""
    return (
        len(key) >= 4
        and any(ch.isalpha() for ch in key)
        and len(key.split()) <= 6
        and _NAME_CHARS.match(key) is not None
    )


class FuzzyIndex:
    def __init__(self, d: Dictionary) -> None:
        pairs = d.names()
        self.names = [n for n, _ in pairs]
        self.ids = [i for _, i in pairs]

    def best(self, key: str, cfg: MatcherConfig) -> tuple[int, str, float] | None:
        hits = process.extract(
            key,
            self.names,
            scorer=fuzz.ratio,
            limit=5,
            score_cutoff=cfg.fuzzy_min_score - cfg.fuzzy_margin,
        )
        if not hits:
            return None
        name, score, idx = hits[0]
        if score < cfg.fuzzy_min_score:
            return None
        top_id = self.ids[idx]
        rivals = [s for _, s, i in hits[1:] if self.ids[i] != top_id]
        if rivals and score - max(rivals) < cfg.fuzzy_margin:
            return None  # two different entities about equally close: abstain
        return top_id, name, float(score)


def fuzzy_stage(
    d: Dictionary, index: FuzzyIndex, text: str, cfg: MatcherConfig
) -> Prediction | None:
    for key in candidate_keys(text):
        if not (cfg.fuzzy_min_length <= len(key) <= cfg.max_key_length):
            continue
        hit = index.best(key, cfg)
        if hit:
            sid, name, score = hit
            return _entity_prediction(d, text, "fuzzy", sid, key, name, score)
    return None


EmbeddingStage = Callable[[Dictionary, str, MatcherConfig], Prediction | None]


def resolve(
    d: Dictionary,
    texts: Sequence[str],
    cfg: MatcherConfig,
    pubchem: PubChemLike | None = None,
    embedding: EmbeddingStage | None = None,
    n_products: Sequence[int] | None = None,
) -> list[Prediction]:
    """`n_products[i]` is how many products use texts[i]; it gates the PubChem route."""
    fuzzy_index = FuzzyIndex(d)
    counts = list(n_products) if n_products is not None else [1] * len(texts)
    out: list[Prediction] = []
    for text, n in zip(texts, counts, strict=True):
        p = (
            exact_stage(d, text)
            or synonym_stage(d, text, pubchem, cfg, n)
            or fuzzy_stage(d, fuzzy_index, text, cfg)
            or (embedding(d, text, cfg) if embedding else None)
            or Prediction(text, None)
        )
        out.append(p)
    return out
