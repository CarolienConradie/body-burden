"""Entity-resolution evaluation, exactly as fixed in clarifications C3 and C4
(docs/analysis_plan_deviations.md).

- A prediction is correct if it names the gold INCI entry, or shares the gold DTXSID.
- Any prediction for a non-resolvable gold string (no INCI, no DTXSID) is wrong.
- Stage precision = correct / predictions made at that stage.
- Cumulative recall = correct predictions up to a stage / resolvable strings.
- Mention-weighted estimates: each sampled string carries weight
  n_mentions x (stratum population strings / stratum sampled strings), the
  inverse-probability weight for estimating per-mention performance.
- 95% CIs: stratified bootstrap, 2,000 resamples, seed 20260921.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from body_burden.resolution.matchers import STAGES

SEED = 20260921
N_BOOT = 2000


def score_rows(gold: pd.DataFrame, preds: pd.DataFrame) -> pd.DataFrame:
    """One row per gold string with `stage`, `predicted`, `correct`, `resolvable` and
    `class_correct`. `gold` needs normalised_text, label_class, gold_inci, gold_dtxsid,
    frequency_stratum, n_mentions; `preds` needs normalised_text, stage, inci, dtxsid,
    entity_class."""
    df = gold.merge(preds, on="normalised_text", how="left", validate="one_to_one")
    g_inci = df["gold_inci"].fillna("").str.upper()
    p_inci = df["inci"].fillna("").str.upper()
    g_dtx = df["gold_dtxsid"].fillna("")
    p_dtx = df["dtxsid"].fillna("")
    df["resolvable"] = (g_inci != "") | (g_dtx != "")
    df["predicted"] = df["stage"].notna()
    same_inci = (g_inci != "") & (g_inci == p_inci)
    same_dtx = (g_dtx != "") & (g_dtx == p_dtx)
    df["correct"] = df["predicted"] & df["resolvable"] & (same_inci | same_dtx)
    df["class_correct"] = df["predicted"] & (df["entity_class"] == df["label_class"])
    return df


def _metrics(df: pd.DataFrame, w: np.ndarray) -> dict[str, float]:
    out: dict[str, float] = {}
    resolvable_w = float(w[df["resolvable"].to_numpy()].sum())
    cum_correct = 0.0
    for stage in STAGES:
        at = (df["stage"] == stage).to_numpy()
        made = float(w[at].sum())
        corr = float(w[at & df["correct"].to_numpy()].sum())
        cum_correct += corr
        out[f"{stage}_predictions"] = made
        out[f"{stage}_precision"] = corr / made if made else float("nan")
        out[f"{stage}_cumulative_recall"] = (
            cum_correct / resolvable_w if resolvable_w else float("nan")
        )
    pred = df["predicted"].to_numpy()
    total_pred = float(w[pred].sum())
    out["overall_precision"] = (
        float(w[pred & df["correct"].to_numpy()].sum()) / total_pred if total_pred else float("nan")
    )
    out["overall_recall"] = out["embedding_cumulative_recall"]
    out["abstention_rate"] = 1 - total_pred / float(w.sum())
    out["false_positive_on_unresolvable"] = (
        float(w[pred & ~df["resolvable"].to_numpy()].sum())
        / float(w[~df["resolvable"].to_numpy()].sum())
        if (~df["resolvable"]).any()
        else float("nan")
    )
    out["class_accuracy_of_predictions"] = (
        float(w[df["class_correct"].to_numpy()].sum()) / total_pred if total_pred else float("nan")
    )
    return out


def weights(df: pd.DataFrame, population: dict[str, dict[str, int]], mode: str) -> np.ndarray:
    if mode == "unweighted":
        return np.ones(len(df))
    sampled = df["frequency_stratum"].map(df["frequency_stratum"].value_counts())
    pop = df["frequency_stratum"].map(lambda s: population[s]["strings"])
    return (df["n_mentions"] * pop / sampled).to_numpy(dtype=float)


def evaluate(scored: pd.DataFrame, population: dict[str, dict[str, int]]) -> dict[str, Any]:
    """Point estimates and stratified-bootstrap CIs: overall (unweighted and
    mention-weighted) and per stratum (unweighted)."""
    rng = np.random.default_rng(SEED)
    groups = {
        s: np.flatnonzero(scored["frequency_stratum"].to_numpy() == s)
        for s in sorted(scored["frequency_stratum"].unique())
    }
    report: dict[str, Any] = {"n": len(scored), "n_resolvable": int(scored["resolvable"].sum())}

    def with_ci(df: pd.DataFrame, mode: str, strata: dict[str, np.ndarray]) -> dict[str, Any]:
        point = _metrics(df, weights(df, population, mode))
        boots: dict[str, list[float]] = {k: [] for k in point}
        for _ in range(N_BOOT):
            idx = np.concatenate(
                [rng.choice(ix, size=len(ix), replace=True) for ix in strata.values()]
            )
            b = df.iloc[idx].reset_index(drop=True)
            m = _metrics(b, weights(b, population, mode))
            for k, v in m.items():
                boots[k].append(v)
        return {
            k: {
                "estimate": point[k],
                "ci95": [
                    float(np.nanpercentile(boots[k], 2.5)),
                    float(np.nanpercentile(boots[k], 97.5)),
                ],
            }
            for k in point
        }

    report["overall_unweighted"] = with_ci(scored, "unweighted", groups)
    report["overall_mention_weighted"] = with_ci(scored, "mention_weighted", groups)
    report["by_stratum"] = {}
    for s, ix in groups.items():
        sub = scored.iloc[ix].reset_index(drop=True)
        report["by_stratum"][s] = with_ci(sub, "unweighted", {s: np.arange(len(sub))})
    return report
