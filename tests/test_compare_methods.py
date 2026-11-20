"""The mixture-method comparison (plan section 9) has to show all three methods it promises."""

from __future__ import annotations

from typing import Any

from scripts.compare_methods import render_markdown, wqs_signs, wqs_summary


def wqs(pct: float, top: str) -> dict[str, Any]:
    return {
        "pct_difference": pct,
        "ci": [pct - 3, pct + 3],
        "p_value_holdout": 0.5,
        "holdout_sd": 0.02,
        "top_weighted": top,
    }


def cell(stratum: str, positive: float, negative: float, qgcomp: float) -> dict[str, Any]:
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
            "converged": True,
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
    cell("postmenopausal", -2.0, 3.0, 2.2),  # both against their constraint
]


def payload() -> dict[str, Any]:
    return {
        "cells": len(CELLS),
        "m3_and_m4_agree_on_direction": "3 of 3",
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
