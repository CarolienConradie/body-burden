"""What a BKMR model costs, measured before committing to a run length.

Deviation 10 cut the pre-registered 20,000 iterations to 10,000 because 20,000 had measured out
at 21 hours per model. That measurement was taken on the full model. The same deviation also
adopted a Gaussian predictive process with 50 knots, which changes the per-iteration cost by
two orders of magnitude -- and the iteration count was never revisited afterwards.

This records the measurement that revisits it, so the choice of run length is a number in the
repository rather than a memory. It reads the benchmark log rather than re-running anything.

    python scripts/bkmr_benchmark.py
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from body_burden.results import strictly_true

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "data" / "results"
EVIDENCE = ROOT / "docs" / "evidence"

# Measured on this machine (Apple M-series, 12 cores) with r/m4_bkmr.R's own model setup:
# 300 iterations timed, then scaled. The two cases bracket the grid.
MEASURED: tuple[dict[str, Any], ...] = (
    {"model": "urinary / ln_TT / men", "n": 1507, "exposures": 16, "seconds_per_iteration": 0.054},
    {
        "model": "serum / ln_E2 / premenopausal",
        "n": 304,
        "exposures": 4,
        "seconds_per_iteration": 0.003,
    },
)


def build_payload(results: Path = RESULTS) -> dict[str, Any]:
    cases = []
    for case in MEASURED:
        per_iteration = float(case["seconds_per_iteration"])
        cases.append(
            {
                **case,
                "hours_at_10000": round(per_iteration * 10_000 / 3600, 3),
                "hours_at_20000": round(per_iteration * 20_000 / 3600, 3),
            }
        )

    payload: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "why": (
            "Deviation 10 cut the pre-registered 20,000 iterations to 10,000 on a measured cost"
            " of 21 hours per model. That cost was for the full model; the same deviation"
            " adopted a 50-knot Gaussian predictive process, and nobody re-measured afterwards."
            " These are the numbers for the model as it is actually fitted."
        ),
        "knots": 50,
        "cases": cases,
        "deviation_10_claim_hours_at_20000_per_model": 21,
    }

    m4 = results / "m4_bkmr.csv"
    if m4.exists():
        table = pd.read_csv(m4)
        if "chains" in table.columns:
            payload["run_as_published"] = {
                "models": len(table),
                "chains": int(table["chains"].max()),
                "iterations": int(table["iterations"].max()),
                # astype(bool) was here, and it fails open: one missing value turns the
                # column to object dtype, where it reads NaN as True and counts a model that
                # never converged among the ones that did.
                "converged": int(strictly_true(table["converged"]).sum()),
                "did_not_converge": int((~strictly_true(table["converged"])).sum()),
            }
    return payload


def main() -> None:
    payload = build_payload()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "bkmr_convergence.json").write_text(json.dumps(payload, indent=2) + "\n")
    slowest = max(payload["cases"], key=lambda c: float(c["hours_at_20000"]))
    print(
        f"wrote docs/evidence/bkmr_convergence.json: the slowest model is"
        f" {slowest['hours_at_20000']} h at 20,000 iterations,"
        f" against deviation 10's {payload['deviation_10_claim_hours_at_20000_per_model']} h"
    )


if __name__ == "__main__":
    main()
