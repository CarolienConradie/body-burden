"""The mixture-method comparison (plan section 9) has to show all three methods it promises."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from scripts.compare_methods import (
    build_payload,
    render_markdown,
    top_weighted,
    wqs_signs,
    wqs_summary,
)

ROOT = Path(__file__).resolve().parents[1]


def wqs(pct: float, top: str) -> dict[str, Any]:
    return {
        "pct_difference": pct,
        "ci": [pct - 3, pct + 3],
        "p_value_holdout": 0.5,
        "holdout_sd": 0.02,
        "top_weighted": top,
    }


def cell(
    stratum: str, positive: float, negative: float, qgcomp: float, converged: bool = True
) -> dict[str, Any]:
    return {
        "mixture": "serum",
        "outcome": "ln_TT",
        "stratum": stratum,
        "m3_qgcomp": {
            "pct_difference": qgcomp,
            "ci": [qgcomp - 5, qgcomp + 5],
            "p_value": 0.3,
            "top_weighted": "PFOS (0.85)",
        },
        "m4_bkmr": {
            "estimate_sd": 0.01,
            "pct_difference_equivalent": 0.5,
            "ci_sd": [-0.1, 0.1],
            "converged": converged,
            "convergence_gap_sd": 0.1,
            "top_weighted": "PFOA (0.56)",
            "pips_discriminate": True,
        },
        "m2_wqs_positive": wqs(positive, "PFOS (0.41)"),
        "m2_wqs_negative": wqs(negative, "PFNA (0.37)"),
        "wqs_signs": wqs_signs(positive, negative),
        "direction_agreement": "agree",
    }


CELLS = [
    cell("premenopausal", 4.796, 4.458, 4.5),  # both indices positive: a direction
    cell("men", 1.2, -0.8, -0.7),  # each follows its constraint: no direction
    # Agrees on direction, but not on a fit anyone can report.
    cell("postmenopausal", -2.0, 3.0, 2.2, converged=False),
]


def payload() -> dict[str, Any]:
    return {
        "cells": len(CELLS),
        "m3_and_m4_agree_on_direction": "3 of 3",
        # Three cells point the same way; only two do it on a BKMR fit that converged. Both
        # numbers are rendered, because the first on its own overstates the agreement.
        "m3_and_m4_agree_on_direction_reportable_bkmr": 2,
        "wqs_fits_available": 6,
        "wqs_fits_expected": 6,
        **wqs_summary(CELLS),
        "comparison": CELLS,
    }


def test_signs_say_whether_wqs_has_a_direction() -> None:
    assert wqs_signs(4.8, 4.5) == "both positive"
    assert wqs_signs(-1.0, -2.0) == "both negative"
    assert wqs_signs(1.2, -0.8) == "split: each follows its constraint"
    assert wqs_signs(-2.0, 3.0) == "split: both against their constraint"


def test_summary_counts_cells_where_both_indices_agree() -> None:
    summary = wqs_summary(CELLS)
    assert summary["wqs_both_directions_same_sign"] == "1 of 3"
    # The one cell with a WQS direction points the same way as qgcomp.
    assert summary["wqs_same_sign_agrees_with_qgcomp"] == "1 of 1"


def test_rendered_comparison_shows_wqs_magnitude_direction_and_weights() -> None:
    md = render_markdown(payload())
    for text in (
        "+4.8%",
        "+4.5%",
        "both positive",
        "PFOS (0.41)",
        "PFNA (0.37)",
        "split: each follows its constraint",
    ):
        assert text in md, f"missing from the comparison: {text}"


def test_rendered_comparison_still_shows_qgcomp_and_bkmr() -> None:
    md = render_markdown(payload())
    assert "qgcomp and BKMR agree on direction in 3 of 3 cells" in md
    assert "PFOA (0.56)" in md


def test_an_agreement_with_a_sampler_that_never_settled_is_not_counted_as_one() -> None:
    """The headline count is what the plan asks for; on its own it overstates the agreement.

    Three of these cells agree on direction and only two of them do it on a converged fit, so
    the line carries both numbers and the row itself says which is which.
    """
    md = render_markdown(payload())
    assert "agree on direction in 3 of 3 cells" in md
    assert "but only **2** of those agreements rest on a BKMR fit that passed" in md
    assert "⚠ did not converge" in md


# --- top_weighted and the published file -------------------------------------------------------


def weights() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"mixture": "serum", "stratum": "men", "variable": "PFOS", "weight": 0.30},
            {"mixture": "serum", "stratum": "men", "variable": "PFOA", "weight": 0.45},
            {"mixture": "serum", "stratum": "men", "variable": "PFNA", "weight": 0.45},
            {"mixture": "serum", "stratum": "women", "variable": "PFHxS", "weight": 0.90},
            {"mixture": "serum", "stratum": "men", "variable": "PFDA", "weight": float("nan")},
        ]
    )


def test_top_weight_is_taken_within_the_cell() -> None:
    # PFHxS has the largest weight overall, but in another stratum.
    assert (
        top_weighted(weights(), {"mixture": "serum", "stratum": "men"}, "weight") == "PFOA (0.45)"
    )


def test_top_weight_tie_goes_to_the_first_row_and_nan_is_ignored() -> None:
    assert top_weighted(weights(), {"stratum": "men"}, "weight") == "PFOA (0.45)"


def test_no_weights_means_no_top_chemical() -> None:
    assert top_weighted(None, {"stratum": "men"}, "weight") is None
    assert top_weighted(weights(), {"stratum": "nobody"}, "weight") is None


def test_rebuilding_from_the_real_results_reproduces_the_published_file() -> None:
    """Local only: the results it reads are git-ignored. In CI this skips."""
    if not (ROOT / "data" / "results" / "m3_qgcomp.csv").exists():
        pytest.skip("no results here: run `make analysis`")
    published = json.loads((ROOT / "docs" / "evidence" / "method_comparison.json").read_text())
    rebuilt = json.loads(json.dumps(build_payload()))
    published.pop("generated_at")
    rebuilt.pop("generated_at")
    assert json.dumps(rebuilt, sort_keys=True) == json.dumps(published, sort_keys=True)
