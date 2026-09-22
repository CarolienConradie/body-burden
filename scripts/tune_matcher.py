"""Tune the matcher on the dev split under rule C6 (docs/analysis_plan_deviations.md).

Calls the real stage functions for every grid point, memoising only the expensive,
config-independent parts (fuzzy search results per key and threshold, text encodings), so
the grid can't drift from the matcher's actual behaviour. Writes the full grid to
docs/evidence/resolution_tuning_grid.csv, and the winner to config/resolution.json.

    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/tune_matcher.py
"""

from __future__ import annotations

import dataclasses
import itertools
import json
from functools import cache
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from body_burden.ingest.pubchem import PubChem
from body_burden.resolution import dictionary, evaluate, identity, matchers
from body_burden.resolution.embedding import EmbeddingIndex, sentence_transformer_encoder
from body_burden.settings import DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
GRID = {
    "fuzzy_min_score": [85, 88, 90, 92, 94, 96],
    "fuzzy_margin": [0, 1, 2, 4],
    "embedding_min_cosine": [0.80, 0.85, 0.88, 0.90, 0.92, 0.95],
    "embedding_margin": [0.0, 0.02, 0.05],
    "pubchem_enabled": [True, False],
}
MIN_STAGE_PRECISION, MIN_STAGE_PREDICTIONS = 0.80, 5


class MemoFuzzy(matchers.FuzzyIndex):
    @cache  # noqa: B019 - one index per run; memory is bounded by the grid
    def _best(self, key: str, min_score: float, margin: float) -> tuple[int, str, float] | None:
        cfg = matchers.MatcherConfig(fuzzy_min_score=min_score, fuzzy_margin=margin)
        return super().best(key, cfg)

    def best(self, key: str, cfg: matchers.MatcherConfig) -> tuple[int, str, float] | None:
        return self._best(key, cfg.fuzzy_min_score, cfg.fuzzy_margin)


def run_config(
    d: dictionary.Dictionary,
    gold: pd.DataFrame,
    cfg: matchers.MatcherConfig,
    fidx: MemoFuzzy,
    emb: EmbeddingIndex | None,
    pc: PubChem,
    dtx: dict[int, str | None],
) -> pd.DataFrame:
    """Same stage order as matchers.resolve, with the embedding stage as configured."""
    preds = []
    for text, n in zip(gold["normalised_text"], gold["n_products"].astype(int), strict=True):
        p = (
            matchers.exact_stage(d, text)
            or matchers.synonym_stage(d, text, pc if cfg.pubchem_enabled else None, cfg, n)
            or matchers.fuzzy_stage(d, fidx, text, cfg)
            or (emb(d, text, cfg) if (emb and cfg.embedding_enabled) else None)
            or matchers.Prediction(text, None)
        )
        if p.substance_id is not None and p.dtxsid is None:
            if p.substance_id not in dtx:
                dtx[p.substance_id] = identity.entity_dtxsid(d, p.substance_id, pc)
            p = dataclasses.replace(p, dtxsid=dtx[p.substance_id])
        preds.append(p)
    return pd.DataFrame([dataclasses.asdict(p) for p in preds])


def main() -> None:
    labels = pd.read_csv(ROOT / "gold" / "dev_labels.csv")
    strings = pd.read_csv(ROOT / "gold" / "dev_strings.csv")[
        ["gold_id", "n_mentions", "n_products"]
    ]
    gold = labels.merge(strings, on="gold_id")
    gold = gold[gold["status"].isin(["confirmed", "corrected", "bulk_accepted"])]

    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    cosing = con.execute(
        "select substance_id, inci_name, inci_usa_name, inn_name, ph_eur_name, chemical_name, "
        "casrn_list from staging.stg_cosing_ingredients"
    ).fetchdf()
    d = dictionary.build(cosing, ROOT / "config" / "resolution_synonyms.yaml")
    base = matchers.MatcherConfig()
    raw_encode = sentence_transformer_encoder(base.embedding_model)
    memo: dict[str, np.ndarray] = {}

    def encode(texts: list[str]) -> np.ndarray:
        missing = [t for t in texts if t not in memo]
        if missing:
            for t, v in zip(missing, raw_encode(missing), strict=True):
                memo[t] = v
        return np.stack([memo[t] for t in texts])

    emb = EmbeddingIndex(
        d, encode, cache=DATA_DIR / "cache" / "embeddings", cache_key=base.embedding_model
    )
    fidx, pc, dtx = MemoFuzzy(d), PubChem(), {}

    rows: list[dict[str, Any]] = []
    keys = list(GRID)
    for values in itertools.product(*(GRID[k] for k in keys)):
        params = dict(zip(keys, values, strict=True))
        cfg = dataclasses.replace(base, **params)
        emb.margin = cfg.embedding_margin
        scored = evaluate.score_rows(gold, run_config(d, gold, cfg, fidx, emb, pc, dtx))
        m = evaluate._metrics(scored, np.ones(len(scored)))
        p, r = m["overall_precision"], m["overall_recall"]
        stage_ok = all(
            m[f"{s}_predictions"] < MIN_STAGE_PREDICTIONS
            or m[f"{s}_precision"] >= MIN_STAGE_PRECISION
            for s in ("synonym", "fuzzy", "embedding")
        )
        rows.append(
            {
                **params,
                **m,
                "f1": 2 * p * r / (p + r) if p + r else 0.0,
                "meets_stage_constraint": stage_ok,
            }
        )
    grid = pd.DataFrame(rows)
    grid.to_csv(ROOT / "docs" / "evidence" / "resolution_tuning_grid.csv", index=False)

    ok = grid[grid["meets_stage_constraint"]]
    if ok.empty:
        raise SystemExit("no configuration meets the stage-precision constraint; see the grid")
    # C6: best F1, then higher precision, then simpler/stricter.
    best = ok.sort_values(
        [
            "f1",
            "overall_precision",
            "pubchem_enabled",
            "fuzzy_min_score",
            "fuzzy_margin",
            "embedding_min_cosine",
            "embedding_margin",
        ],
        ascending=[False, False, True, False, False, False, False],
    ).iloc[0]
    chosen = {k: (bool(best[k]) if k == "pubchem_enabled" else float(best[k])) for k in keys}
    # A stage that can't meet the precision floor anywhere is switched off, per C6.
    if not ok["embedding_predictions"].gt(0).any():
        chosen["embedding_enabled"] = False
    (ROOT / "config" / "resolution.json").write_text(json.dumps(chosen, indent=2) + "\n")
    print(
        json.dumps(
            {
                "chosen": chosen,
                "dev_f1": float(best["f1"]),
                "dev_precision": float(best["overall_precision"]),
                "dev_recall": float(best["overall_recall"]),
                "grid_points": len(grid),
                "meeting_constraint": len(ok),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
