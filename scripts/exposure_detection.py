"""Detection rates per exposure, and the modelling tier each one earns.

Analysis plan section 5: >= 70% detected is continuous and eligible for the mixture models,
30-70% is modelled as detected vs not and single-chemical only, below 30% is descriptive.
The rule reads the exposure data only. This runs, and its output is committed, **before** any
outcome model is fitted (clarification C8), which is the point of writing it to a file.

    python scripts/exposure_detection.py
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from body_burden.nhanes import analytic
from body_burden.nhanes.assets import G_DICHLOROPHENOLS, G_PFAS, G_PHENOLS, G_PHTHALATES

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
OUT = ROOT / "docs" / "evidence" / "exposure_detection.json"
CONTINUOUS, BINARY, DESCRIPTIVE = 0.70, 0.30, 0.0

# Analyte labels for everything that reaches a model, including the derived sums.
LABELS: dict[str, str] = {
    **analytic.URINARY,
    **analytic.SERUM_SINGLE,
    "sumDEHP": "Σ DEHP",
    "PFOA": "PFOA (n + Sb)",
    "PFOS": "PFOS (n + Sm)",
    "PFOA_ss": "PFOA, 2013-14 surplus serum (S8)",
    "PFOS_ss": "PFOS, 2013-14 surplus serum (S8)",
}


def tier(fraction: float) -> str:
    if fraction >= CONTINUOUS:
        return "continuous"
    if fraction >= BINARY:
        return "binary"
    return "descriptive"


def rates(
    df: pd.DataFrame, columns: list[str], matrix: str, weight: str
) -> list[dict[str, object]]:
    rows = []
    for column in columns:
        detected = df[column + "_detected"]
        measured = detected.notna()
        n_measured = int(measured.sum())
        if not n_measured:
            raise ValueError(f"{column} has no measurements in the analytic sample")
        hit = detected.fillna(False).astype(bool)
        fraction = float(hit[measured].mean())
        weights = df.loc[measured, weight]
        rows.append(
            {
                "variable": column,
                "analyte": LABELS.get(column, column),
                "matrix": matrix,
                "n_measured": n_measured,
                "n_detected": int(hit.sum()),
                "detected_fraction": round(fraction, 4),
                # Reported for context only: the plan's rule uses the unweighted fraction.
                "detected_fraction_weighted": round(
                    float((hit[measured] * weights).sum() / weights.sum()), 4
                ),
                "tier": tier(fraction),
            }
        )
    return sorted(rows, key=lambda r: -float(r["detected_fraction"]))  # type: ignore[arg-type]


def main() -> None:
    main_df = pd.read_parquet(DERIVED / "nhanes_analytic" / "nhanes_analytic.parquet")
    thyroid_df = pd.read_parquet(DERIVED / "nhanes_thyroid" / "nhanes_thyroid.parquet")
    sample = main_df[main_df["in_analytic_sample"]]
    thyroid = thyroid_df[thyroid_df["in_analytic_sample"]]

    urinary = [*analytic.URINARY, "sumDEHP"]
    serum = ["PFOA", "PFOS", *analytic.SERUM_SINGLE]
    payload = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "rule": {
            "continuous": ">= 0.70",
            "binary": "0.30 - 0.70",
            "descriptive": "< 0.30",
            "source": "docs/analysis_plan.md section 5",
        },
        "samples": {
            "hormone_urinary_2013_16": len(sample),
            "hormone_serum_2015_16": int((sample["cycle"] == "I").sum()),
            "thyroid_2011_12": len(thyroid),
        },
        "hormone_arm": {
            "urinary_2013_16": rates(sample, urinary, "urine", "wt_pooled"),
            "serum_2015_16": rates(sample[sample["cycle"] == "I"], serum, "serum", "wt_cycle"),
            "serum_surplus_2013_14": rates(
                sample[sample["cycle"] == "H"], ["PFOA_ss", "PFOS_ss"], "serum", "WTSSBH2Y"
            ),
        },
        "thyroid_arm_2011_12": {
            "urinary": rates(
                thyroid,
                G_PHENOLS + G_DICHLOROPHENOLS + G_PHTHALATES + ["sumDEHP"],
                "urine",
                "wt_cycle",
            ),
            "serum": rates(thyroid, G_PFAS, "serum", "wt_cycle"),
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n")

    for arm, blocks in (
        ("hormone", payload["hormone_arm"]),
        ("thyroid", payload["thyroid_arm_2011_12"]),
    ):
        for block, rows in blocks.items():  # type: ignore[union-attr]
            counts: dict[str, int] = {}
            for row in rows:
                counts[str(row["tier"])] = counts.get(str(row["tier"]), 0) + 1
            print(f"{arm}/{block}: {counts}")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
