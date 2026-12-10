"""scripts/phase5_report.py transcribes every Phase 5 result into the evidence file that the
reports, the README and the explorer quote. It computes almost nothing, which is exactly why a
wrong filter or an off-by-one threshold would travel everywhere unnoticed."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from scripts.phase5_report import ESS_LIMIT, RHAT_LIMIT, build_payload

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
    assert build_payload(*dirs)["incomplete"] == [
        "M2 (WQS)",
        "M4 (BKMR)",
        "minimum detectable effect",
        "positive and negative controls",
        "permutation calibration",
    ]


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


MDE_COLUMNS = [
    "arm",
    "outcome",
    "analyte",
    "matrix",
    "stratum",
    "primary",
    "se",
    "design_df",
    "pct_difference",
    "mde_nominal_pct",
    "mde_corrected_pct",
    "detection_floor_pct",
    "observed_abs_pct",
    "powered_for_observed",
]


def mde_row(
    *,
    arm: str = "hormones",
    stratum: str = "men",
    matrix: str = "urine",
    primary: bool = True,
    observed: float = 1.0,
    mde: float | None = 5.0,
    analyte: str = "BPA",
) -> dict[str, Any]:
    return {
        "arm": arm,
        "outcome": "ln_TT",
        "analyte": analyte,
        "matrix": matrix,
        "stratum": stratum,
        "primary": primary,
        "se": 0.01,
        "design_df": 30,
        "pct_difference": observed,
        "mde_nominal_pct": None if mde is None else mde * 0.7,
        "mde_corrected_pct": mde,
        "detection_floor_pct": None if mde is None else mde * 0.8,
        "observed_abs_pct": abs(observed),
        "powered_for_observed": None if mde is None else abs(observed) >= mde,
    }


def write_mde(results: Path, rows: list[dict[str, Any]]) -> None:
    pd.DataFrame(rows, columns=MDE_COLUMNS).to_csv(results / "mde.csv", index=False)


def test_mde_is_named_as_incomplete_until_it_has_been_computed(
    dirs: tuple[Path, Path],
) -> None:
    assert "minimum detectable effect" in build_payload(*dirs)["incomplete"]


def test_secondary_outcomes_and_unusable_models_stay_out_of_the_mde_summary(
    dirs: tuple[Path, Path],
) -> None:
    results, _ = dirs
    write_mde(
        results,
        [
            mde_row(mde=4.0),
            mde_row(mde=6.0),
            mde_row(primary=False, mde=None),  # secondary outcome: no correction applies
            mde_row(mde=None),  # a model whose SE could not support a threshold
        ],
    )
    block = build_payload(*dirs)["minimum_detectable_effect"]
    assert block["estimates"] == 2
    assert block["median_corrected_pct"] == pytest.approx(5.0)


def test_the_corrected_threshold_is_the_one_summarised(dirs: tuple[Path, Path]) -> None:
    results, _ = dirs
    write_mde(results, [mde_row(mde=10.0)])
    block = build_payload(*dirs)["minimum_detectable_effect"]
    # The nominal threshold is deliberately the smaller, flattering number. Reporting it as the
    # headline would overstate what the study ruled out.
    assert block["median_corrected_pct"] == pytest.approx(10.0)
    assert block["median_nominal_pct"] == pytest.approx(7.0)
    assert block["median_nominal_pct"] < block["median_corrected_pct"]


def test_an_estimate_is_only_powered_when_it_reaches_its_own_threshold(
    dirs: tuple[Path, Path],
) -> None:
    results, _ = dirs
    write_mde(
        results,
        [
            mde_row(observed=12.0, mde=10.0, analyte="over"),
            mde_row(observed=10.0, mde=10.0, analyte="exactly"),
            mde_row(observed=9.9, mde=10.0, analyte="under"),
        ],
    )
    assert build_payload(*dirs)["minimum_detectable_effect"]["powered_for_observed_effect"] == 2


def test_cells_are_ranked_so_the_weakest_stratum_cannot_hide(dirs: tuple[Path, Path]) -> None:
    results, _ = dirs
    write_mde(
        results,
        [
            mde_row(stratum="men", mde=3.0),
            mde_row(stratum="premenopausal", matrix="serum", mde=19.0),
            mde_row(stratum="postmenopausal", mde=7.0),
        ],
    )
    block = build_payload(*dirs)["minimum_detectable_effect"]
    assert block["best_powered_cell"]["stratum"] == "men"
    assert block["worst_powered_cell"]["stratum"] == "premenopausal"
    assert block["worst_powered_cell"]["median_corrected_pct"] == pytest.approx(19.0)
    assert [c["median_corrected_pct"] for c in block["by_cell"]] == [3.0, 7.0, 19.0]


def test_the_powered_count_is_reported_per_arm_not_only_as_a_total(
    dirs: tuple[Path, Path],
) -> None:
    """The explorer quotes this in a sentence about sex hormones. A single total would let the
    thyroid arm's survivor answer a question it was not asked."""
    results, _ = dirs
    write_mde(
        results,
        [
            mde_row(arm="hormones", observed=1.0, mde=10.0),
            mde_row(arm="hormones", observed=2.0, mde=10.0),
            mde_row(arm="thyroid", observed=12.0, mde=10.0, analyte="PrP"),
        ],
    )
    block = build_payload(*dirs)["minimum_detectable_effect"]
    assert block["powered_for_observed_effect"] == 1
    assert block["powered_for_observed_effect_by_arm"] == {"hormones": 0, "thyroid": 1}
    assert block["hormone_arm_estimates"] == 2


def write_controls(results: Path, checks: list[dict[str, Any]]) -> None:
    (results / "controls.json").write_text(json.dumps({"note": "controls", "checks": checks}))


def control(
    passed: bool | None, name: str = "cotinine vs total testosterone, men"
) -> dict[str, Any]:
    return {
        "control": "positive" if passed is not None else "context",
        "check": name,
        "pct_difference": 0.9,
        "ci_low": 0.35,
        "ci_high": 1.47,
        "p_value": 0.0023,
        "n": 1500,
        "expectation": "positive and significant",
        "passed": passed,
    }


def test_a_failing_positive_control_is_counted_not_buried(dirs: tuple[Path, Path]) -> None:
    results, _ = dirs
    write_controls(results, [control(True), control(False, "sham vs SHBG, men")])
    block = build_payload(*dirs)["controls"]
    assert (block["graded"], block["failed"]) == (2, 1)


def test_ungraded_controls_are_not_counted_as_passes(dirs: tuple[Path, Path]) -> None:
    """SHBG has no pre-stated direction, so it is reported without a criterion. Counting it as a
    pass would claim the pipeline reproduced a known answer that was never asserted."""
    results, _ = dirs
    write_controls(results, [control(True), control(None, "cotinine vs SHBG, men")])
    block = build_payload(*dirs)["controls"]
    assert (block["graded"], block["failed"], block["reported_only"]) == (1, 0, 1)
    assert len(block["detail"]) == 2


def test_controls_are_named_as_incomplete_until_they_have_been_run(
    dirs: tuple[Path, Path],
) -> None:
    assert "positive and negative controls" in build_payload(*dirs)["incomplete"]


M4_BASE: dict[str, Any] = {
    "mixture": "urinary",
    "outcome": "ln_E2",
    "stratum": "postmenopausal",
    "n": 713,
    "n_exposures": 16,
    "est_75_vs_50": -0.107,
    "sd_75_vs_50": 0.05,
    "ci_low": -0.204,
    "ci_high": -0.010,
    "max_pip": 0.49,
    "top_chemical": "BPS",
    "n_pip_over_50": 0,
    "chains": 4,
    "iterations": 20000,
    "burn_in": 10000,
    "knots": 50,
    "worst_parameter": "r_URXBPS",
    "parameters_monitored": 60,
    "parameters_constant": 0,
    "between_chain_spread_sd": 0.4,
    "converge_gap_sd": 0.23,
}


def m4_row(*, rhat: float, ess: float, **over: Any) -> dict[str, Any]:
    row = {**M4_BASE, **over, "rhat_max": rhat, "ess_min": ess}
    row["converged"] = rhat < 1.05 and ess >= 400
    return row


def write_m4(results: Path, rows: list[dict[str, Any]]) -> None:
    pd.DataFrame(rows).to_csv(results / "m4_bkmr.csv", index=False)


def test_a_failed_model_keeps_its_estimate_but_loses_its_interval(
    dirs: tuple[Path, Path],
) -> None:
    """Withdrawing a number is not deleting it from the record; publishing its interval is worse.

    A 95% interval describes a posterior the sampler never reached. Carrying one in the same row
    as a `did_not_converge` label invites exactly the use the label forbids, so the interval is
    dropped and the point estimate stays — which is also what the appendix table shows.
    """
    results, _ = dirs
    write_m4(results, [m4_row(rhat=1.01, ess=1500), m4_row(rhat=1.62, ess=271)])
    block = build_payload(*dirs)["m4_bkmr"]

    assert block["reportable"] == 1
    assert block["did_not_converge"] == 1

    (reportable,) = block["estimates_reportable"]
    assert "ci_low" in reportable and "ci_high" in reportable

    (failed,) = block["estimates_did_not_converge"]
    assert "est_75_vs_50" in failed, "the point estimate is still on the record"
    assert "rhat_max" in failed and "ess_min" in failed, "and so is why it was withdrawn"
    assert "ci_low" not in failed
    assert "ci_high" not in failed


def test_a_monitored_parameter_that_never_moved_is_visible_in_the_evidence(
    dirs: tuple[Path, Path],
) -> None:
    """A constant parameter is skipped by the gate, so the count is the only thing that shows it.

    This is not hypothetical: r/m4_bkmr.R used to monitor the exposure-response surface through
    fit$h.hat, which kmbayes leaves frozen unless est.h = TRUE. Every model reported one constant
    parameter for months and nothing read the number.
    """
    results, _ = dirs
    write_m4(results, [m4_row(rhat=1.01, ess=1500, parameters_monitored=58, parameters_constant=1)])
    block = build_payload(*dirs)["m4_bkmr"]
    assert block["parameters_constant"] == 1
    assert block["parameters_monitored"] == 58
    # and it does not quietly fail the model either: a constant is not a convergence failure
    assert block["reportable"] == 1


def test_a_model_that_did_not_converge_is_not_among_the_reportable_estimates(
    dirs: tuple[Path, Path],
) -> None:
    results, _ = dirs
    write_m4(
        results,
        [
            m4_row(rhat=1.01, ess=1500, stratum="men"),
            m4_row(rhat=1.10, ess=1500, stratum="postmenopausal"),
            m4_row(rhat=1.01, ess=120, stratum="premenopausal"),
        ],
    )
    block = build_payload(*dirs)["m4_bkmr"]
    assert (block["reportable"], block["did_not_converge"]) == (1, 2)
    assert [r["stratum"] for r in block["estimates_reportable"]] == ["men"]
    # The estimate itself must not appear in the reportable list, which is what a README quotes.
    assert all(r["stratum"] != "postmenopausal" for r in block["estimates_reportable"])


def test_a_failing_model_is_still_listed_with_why_it_failed(dirs: tuple[Path, Path]) -> None:
    """Dropping it silently would be its own kind of dishonesty: the model was run."""
    results, _ = dirs
    write_m4(results, [m4_row(rhat=1.30, ess=90, worst_parameter="lambda")])
    block = build_payload(*dirs)["m4_bkmr"]
    assert block["models"] == 1
    failed = block["estimates_did_not_converge"]
    assert len(failed) == 1
    assert failed[0]["rhat_max"] == pytest.approx(1.30)
    assert failed[0]["ess_min"] == pytest.approx(90)
    assert failed[0]["worst_parameter"] == "lambda"


def test_the_gate_is_the_stated_rule_and_both_halves_bind(dirs: tuple[Path, Path]) -> None:
    results, _ = dirs
    write_m4(
        results,
        [
            m4_row(rhat=1.0499, ess=400, stratum="a"),  # both just inside
            m4_row(rhat=1.05, ess=5000, stratum="b"),  # R-hat exactly at the limit: out
            m4_row(rhat=1.0, ess=399, stratum="c"),  # ESS one short: out
        ],
    )
    block = build_payload(*dirs)["m4_bkmr"]
    assert [r["stratum"] for r in block["estimates_reportable"]] == ["a"]
    assert f"{RHAT_LIMIT}" in block["rule"] and f"{ESS_LIMIT}" in block["rule"]


def test_an_old_result_file_is_not_assumed_to_have_converged(dirs: tuple[Path, Path]) -> None:
    """The single-chain run had no diagnostics. Treating that as a pass is the mistake this
    whole change exists to correct, so absence of evidence is reported as absence."""
    results, _ = dirs
    legacy = {k: v for k, v in M4_BASE.items() if k not in {"chains", "burn_in"}}
    write_m4(results, [legacy])
    block = build_payload(*dirs)["m4_bkmr"]
    assert block["reportable"] == 0
    assert "predates" in block["diagnostics"]
    assert "estimates_reportable" not in block


def test_the_superseded_diagnostic_is_kept_so_the_two_can_be_compared(
    dirs: tuple[Path, Path],
) -> None:
    results, _ = dirs
    write_m4(results, [m4_row(rhat=1.40, ess=200, converge_gap_sd=0.02)])
    block = build_payload(*dirs)["m4_bkmr"]
    assert block["superseded_worst_half_gap_sd"] == pytest.approx(0.02)
    assert block["worst_rhat"] == pytest.approx(1.40)


def test_the_convergence_rule_is_the_same_number_in_r_and_in_python() -> None:
    """The limits live in r/common.R (which applies them) and in this script (which reports
    them). Two copies of a rule drift, and a reported rule that is not the applied rule is
    worse than no rule, so they are checked against each other."""
    common = (ROOT / "r" / "common.R").read_text()
    r_limits = dict(re.findall(r"^(RHAT_LIMIT|ESS_LIMIT) <- ([0-9.]+)$", common, re.MULTILINE))
    assert r_limits == {"RHAT_LIMIT": str(RHAT_LIMIT), "ESS_LIMIT": str(ESS_LIMIT)}


def test_a_missing_convergence_flag_is_not_read_as_converged(dirs: tuple[Path, Path]) -> None:
    """One missing value turns the column to object dtype, where a naive bool cast maps both
    "FALSE" and NaN to True. A gate that fails open is worse than no gate."""
    results, _ = dirs
    rows = [
        m4_row(rhat=1.01, ess=1500, stratum="fine"),
        m4_row(rhat=1.90, ess=20, stratum="broken"),
        m4_row(rhat=1.01, ess=1500, stratum="unknown"),
    ]
    rows[2]["converged"] = None  # a model whose diagnostics could not be computed
    write_m4(results, rows)
    block = build_payload(*dirs)["m4_bkmr"]
    assert [r["stratum"] for r in block["estimates_reportable"]] == ["fine"]
    assert block["did_not_converge"] == 2


def test_the_flag_survives_being_written_as_text(dirs: tuple[Path, Path]) -> None:
    results, _ = dirs
    rows = [m4_row(rhat=1.01, ess=1500, stratum="yes"), m4_row(rhat=1.9, ess=10, stratum="no")]
    rows[0]["converged"] = "TRUE"
    rows[1]["converged"] = "FALSE"
    write_m4(results, rows)
    block = build_payload(*dirs)["m4_bkmr"]
    assert [r["stratum"] for r in block["estimates_reportable"]] == ["yes"]


# --- calibration: what chance alone produces, read from the permutation runs -------------------


def write_permutations(results: Path) -> None:
    """Four permutations of a two-family grid, two estimates per family, with known answers."""
    rows = []
    grid = [
        # permutation 1: two nominal hits, one survivor, in the ln_TT family only
        (1, [0.01, 0.5, 0.03, 0.6], [0.02, 0.9, 0.2, 0.9]),
        # permutation 2: p exactly 0.05 is not a hit, and nothing survives
        (2, [0.05, 0.5, 0.5, 0.5], [0.2, 0.9, 0.9, 0.9]),
        # permutation 3: two nominal hits, neither survives correction
        (3, [0.04, 0.04, 0.5, 0.5], [0.08, 0.08, 0.9, 0.9]),
        # permutation 4: a survivor in both families
        (4, [0.001, 0.5, 0.002, 0.5], [0.002, 0.9, 0.004, 0.9]),
    ]
    for permutation, ps, qs in grid:
        for i, (p, q) in enumerate(zip(ps, qs, strict=True)):
            outcome = "ln_TT" if i < 2 else "ln_E2"
            rows.append(
                {
                    "permutation": permutation,
                    "outcome": outcome,
                    "stratum": "men",
                    "analyte": f"X{i}",
                    "p_value": p,
                    "q_value": q,
                }
            )
    pd.DataFrame(rows).to_csv(results / "permutation_freedman-lane.csv", index=False)
    pd.DataFrame(
        [
            {"group": "all", "scheme": "exposure", "hit_rate_05": 0.10, "inflation": 2.0},
            {"group": "all", "scheme": "freedman-lane", "hit_rate_05": 0.06, "inflation": 1.2},
            {"group": "urine", "scheme": "freedman-lane", "hit_rate_05": 0.07, "inflation": 1.4},
        ]
    ).to_csv(results / "permutation_summary.csv", index=False)


def test_calibration_counts_hits_and_survivors_per_permutation(dirs: tuple[Path, Path]) -> None:
    write_permutations(dirs[0])
    block = build_payload(*dirs)["calibration"]
    assert (block["permutations"], block["estimates_per_permutation"]) == (4, 4)
    assert block["families_per_permutation"] == 2
    # nominal hits per permutation are 2, 0, 2, 2: p = 0.05 exactly does not count
    assert block["nominal_median"] == 2.0
    assert (block["nominal_90_low"], block["nominal_90_high"]) == (0.3, 2.0)
    assert block["permutations_with_a_survivor"] == 2
    assert block["share_with_a_survivor"] == 0.5
    # 8 families in all; a survivor in three of them
    assert block["family_survivor_rate"] == 0.375


def test_calibration_takes_the_scheme_the_reports_quote(dirs: tuple[Path, Path]) -> None:
    """permute.R also runs a cruder exposure-only scheme; its inflation must not be quoted."""
    write_permutations(dirs[0])
    block = build_payload(*dirs)["calibration"]
    assert block["scheme"] == "freedman-lane"
    assert (block["hit_rate_05"], block["inflation"]) == (0.06, 1.2)


def test_calibration_is_named_as_incomplete_until_it_has_been_run(
    dirs: tuple[Path, Path],
) -> None:
    payload = build_payload(*dirs)
    assert "calibration" not in payload
    assert "permutation calibration" in payload["incomplete"]
