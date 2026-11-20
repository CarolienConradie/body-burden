"""scripts/phase5_report.py transcribes every Phase 5 result into the evidence file that the
reports, the README and the explorer quote. It computes almost nothing, which is exactly why a
wrong filter or an off-by-one threshold would travel everywhere unnoticed."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from scripts.phase5_report import build_payload

from tests.test_evidence_sanity import problems

ROOT = Path(__file__).resolve().parents[1]
M1_COLUMNS = [
    "outcome",
    "stratum",
    "analyte",
    "scale",
    "matrix",
    "design_df",
    "n",
    "pct_difference",
    "ci_low",
    "ci_high",
    "p_value",
    "q_value",
]


def m1_row(outcome: str, p: float, q: float, analyte: str = "BPA") -> dict[str, Any]:
    return {
        "outcome": outcome,
        "stratum": "men",
        "analyte": analyte,
        "scale": "per doubling",
        "matrix": "urine",
        "design_df": 30,
        "n": 500,
        "pct_difference": 1.0,
        "ci_low": -1.0,
        "ci_high": 3.0,
        "p_value": p,
        "q_value": q,
    }


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    results, evidence = tmp_path / "results", tmp_path / "evidence"
    results.mkdir()
    evidence.mkdir()
    m1 = [
        m1_row("ln_TT", 0.01, 0.04, "BPA"),  # survives and is nominal
        m1_row("ln_E2", 0.05, 0.30, "BPS"),  # p exactly 0.05: not nominal
        m1_row("ln_SHBG", 0.20, 0.60, "MEP"),
        m1_row("ln_E2", 0.40, 0.70, "PFOS"),
        m1_row("ln_FAI", 0.001, 0.01, "TCS"),  # secondary outcome: must not count
    ]
    pd.DataFrame(m1, columns=M1_COLUMNS).to_csv(results / "m1_single.csv", index=False)
    pd.DataFrame(
        [
            {
                "mixture": "urinary",
                "outcome": "ln_TT",
                "stratum": "men",
                "n": 500,
                "n_exposures": 16,
                "pct_difference": -2.0,
                "ci_low": -5.0,
                "ci_high": 1.0,
                "p_value": 0.2,
                "q_value": 0.4,
                "nonlinearity_p": 0.5,
            }
        ]
    ).to_csv(results / "m3_qgcomp.csv", index=False)
    (results / "validation.json").write_text(
        json.dumps(
            {
                "checks": [
                    {"check": "a", "value": 1, "expectation": "x", "passed": True},
                    {"check": "b", "value": 2, "expectation": "y", "passed": False},
                ]
            }
        )
    )
    (evidence / "exposure_detection.json").write_text(
        json.dumps(
            {
                "samples": {"hormone_urinary_2013_16": 500},
                "hormone_arm": {
                    "urinary_2013_16": [
                        {"analyte": "BPA", "tier": "continuous"},
                        {"analyte": "BuP", "tier": "descriptive"},
                    ]
                },
            }
        )
    )
    return results, evidence


def test_secondary_outcomes_stay_out_of_the_primary_counts(dirs: tuple[Path, Path]) -> None:
    m1 = build_payload(*dirs)["m1_single_chemical"]
    assert m1["estimates"] == 5
    assert m1["primary_estimates"] == 4
    assert m1["expected_by_chance"] == pytest.approx(0.2)
    # The secondary outcome's q of 0.01 would be the minimum if it leaked in.
    assert m1["smallest_q"] == pytest.approx(0.04)


def test_thresholds_are_strict(dirs: tuple[Path, Path]) -> None:
    m1 = build_payload(*dirs)["m1_single_chemical"]
    assert m1["survive_bh"] == 1
    assert m1["nominally_significant"] == 1  # p = 0.05 is not below 0.05


def test_strongest_estimates_are_ordered_by_p(dirs: tuple[Path, Path]) -> None:
    strongest = build_payload(*dirs)["m1_single_chemical"]["strongest"]
    assert [r["analyte"] for r in strongest] == ["BPA", "BPS", "MEP", "PFOS"]


def test_failed_known_answer_checks_are_counted(dirs: tuple[Path, Path]) -> None:
    validation = build_payload(*dirs)["validation"]
    assert (validation["checks"], validation["failed"]) == (2, 1)


def test_missing_slow_models_are_named_not_hidden(dirs: tuple[Path, Path]) -> None:
    assert build_payload(*dirs)["incomplete"] == ["M2 (WQS)", "M4 (BKMR)"]


def test_wqs_fits_against_their_direction_are_counted(dirs: tuple[Path, Path]) -> None:
    results, _ = dirs
    rows = [("positive", 2.0), ("positive", -1.0), ("negative", -3.0), ("negative", 0.5)]
    pd.DataFrame(
        [
            {
                "mixture": "urinary",
                "outcome": "ln_TT",
                "stratum": "men",
                "direction": d,
                "pct_difference": pct,
                "ci_low": pct - 2,
                "ci_high": pct + 2,
                "p_value_holdout": 0.3,
                "q_value": 0.5,
                "holdout_sd": 0.02,
                "n": 500,
                "holdouts": 10,
            }
            for d, pct in rows
        ]
    ).to_csv(results / "m2_wqs.csv", index=False)
    m2 = build_payload(*dirs)["m2_wqs"]
    assert m2["estimates_contradicting_their_direction"] == 2
    assert "M2 (WQS)" not in build_payload(*dirs)["incomplete"]


def test_the_payload_holds_only_possible_statistics(dirs: tuple[Path, Path]) -> None:
    assert problems(build_payload(*dirs)) == []


def test_rebuilding_from_the_real_results_reproduces_the_published_file() -> None:
    """Local only: the results it reads are git-ignored. In CI this skips."""
    results = ROOT / "data" / "results"
    if not (results / "m1_single.csv").exists():
        pytest.skip("no results here: run `make analysis`")
    published = json.loads((ROOT / "docs" / "evidence" / "phase5.json").read_text())
    rebuilt = json.loads(json.dumps(build_payload(results, ROOT / "docs" / "evidence")))
    published.pop("generated_at")
    rebuilt.pop("generated_at")
    assert json.dumps(rebuilt, sort_keys=True) == json.dumps(published, sort_keys=True)
