"""Collect every Phase 5 result into one evidence file.

Nothing here computes a statistic: it reads what the R scripts wrote, checks the pieces agree,
and writes docs/evidence/phase5.json. The report and the README quote that file, so no number in
prose is typed by hand.

    python scripts/phase5_report.py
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
PRIMARY = ["ln_TT", "ln_E2", "ln_SHBG"]
# The rule, in the same words as r/common.R. If these drift apart, the tests say so.
RHAT_LIMIT = 1.05
ESS_LIMIT = 400
# The permutation scheme the reports quote; permute.R also runs a cruder exposure-only one.
CALIBRATION_SCHEME = "freedman-lane"
M4_COLUMNS = [
    "mixture",
    "outcome",
    "stratum",
    "n",
    "est_75_vs_50",
    "ci_low",
    "ci_high",
    "max_pip",
    "top_chemical",
    "n_pip_over_50",
    "rhat_max",
    "ess_min",
    "worst_parameter",
    "between_chain_spread_sd",
    "converge_gap_sd",
]
# An interval is the one thing a failed model does not get. The appendix table omits them for the
# same reason: a 95% interval is a statement about a posterior the sampler never reached, and a
# machine-readable file that carries it alongside a `did_not_converge` label invites exactly the
# use the label forbids. The point estimate stays, because the appendix lists it and withdrawing a
# number is not the same as deleting it from the record.
M4_COLUMNS_NOT_REPORTABLE = [c for c in M4_COLUMNS if c not in {"ci_low", "ci_high"}]
M4_COLUMNS_LEGACY = [
    c
    for c in M4_COLUMNS
    if c not in {"rhat_max", "ess_min", "worst_parameter", "between_chain_spread_sd"}
]


def read(results: Path, name: str) -> pd.DataFrame | None:
    path = results / name
    return pd.read_csv(path) if path.exists() else None


def records(df: pd.DataFrame, columns: list[str], limit: int | None = None) -> list[dict[str, Any]]:
    out = df[columns].round(4)
    if limit is not None:
        out = out.head(limit)
    return [{str(k): v for k, v in row.items()} for row in out.to_dict(orient="records")]


def m1_block(m1: pd.DataFrame) -> dict[str, Any]:
    primary = m1[m1["outcome"].isin(PRIMARY)]
    survivors = primary[primary["q_value"] < 0.05]
    nominal = primary[primary["p_value"] < 0.05]
    return {
        "estimates": len(m1),
        "primary_estimates": len(primary),
        "nominally_significant": len(nominal),
        "expected_by_chance": round(len(primary) * 0.05, 1),
        "survive_bh": len(survivors),
        "smallest_q": round(float(primary["q_value"].min()), 4),
        "design_df": {str(k): int(v) for k, v in m1.groupby("matrix")["design_df"].max().items()},
        "strongest": records(
            primary.nsmallest(10, "p_value"),
            [
                "outcome",
                "stratum",
                "analyte",
                "scale",
                "pct_difference",
                "ci_low",
                "ci_high",
                "p_value",
                "q_value",
                "n",
            ],
        ),
    }


def mde_block(mde: pd.DataFrame) -> dict[str, Any]:
    """What each model could have found, so the null can be read as a bound rather than a shrug.

    `mde_corrected_pct` is the effect a model would detect 80% of the time at the Benjamini-
    Hochberg rung an estimate faces when nothing else in its family is significant. It is
    computed from the standard error, never from the estimate, so it is not post-hoc power.
    """
    primary = mde[mde["primary"] & mde["mde_corrected_pct"].notna()]
    by_cell = (
        primary.groupby(["arm", "matrix", "stratum"])["mde_corrected_pct"]
        .median()
        .round(2)
        .reset_index()
        .sort_values("mde_corrected_pct")
        .rename(columns={"mde_corrected_pct": "median_corrected_pct"})
    )
    cells = records(by_cell, ["arm", "matrix", "stratum", "median_corrected_pct"])
    hormones = primary[primary["arm"] == "hormones"]
    return {
        "power": 0.80,
        "estimates": len(primary),
        "note": (
            "Minimum detectable effect per doubling of exposure, at 80% power. Computed from each"
            " model's standard error and design degrees of freedom, not from its estimate: this is"
            " a property of the design, not post-hoc power. The corrected threshold is BH q/k,"
            " the rung an estimate must clear when it is the only signal in its family of k."
        ),
        "median_nominal_pct": round(float(primary["mde_nominal_pct"].median()), 2),
        "median_corrected_pct": round(float(primary["mde_corrected_pct"].median()), 2),
        "hormone_arm_median_corrected_pct": round(float(hormones["mde_corrected_pct"].median()), 2),
        "powered_for_observed_effect": int(primary["powered_for_observed"].sum()),
        # Per arm as well as overall: the thyroid arm's one powered estimate must not be
        # quoted in a sentence about sex hormones, which is exactly what a single total invites.
        "powered_for_observed_effect_by_arm": {
            str(arm): int(count)
            for arm, count in primary.groupby("arm")["powered_for_observed"].sum().items()
        },
        "hormone_arm_estimates": len(hormones),
        "best_powered_cell": cells[0],
        "worst_powered_cell": cells[-1],
        "by_cell": cells,
        "largest_observed": records(
            hormones.nlargest(5, "observed_abs_pct"),
            [
                "outcome",
                "stratum",
                "analyte",
                "observed_abs_pct",
                "detection_floor_pct",
                "mde_corrected_pct",
                "powered_for_observed",
            ],
        ),
    }


def calibration_block(perms: pd.DataFrame, summary: pd.DataFrame | None) -> dict[str, Any]:
    """What chance alone produces in this grid, read from the permutation runs (r/permute.R).

    Each permutation refits the whole primary grid with the link between exposure and outcome
    broken (Freedman-Lane), so every hit inside it is a false one. The reports quote the median
    count of nominal hits and the share of permutations with any survivor; both used to exist
    only in what permute.R printed, which no check could see.
    """
    nominal = perms.groupby("permutation")["p_value"].apply(lambda p: int((p < 0.05).sum()))
    survivors = perms.groupby("permutation")["q_value"].apply(lambda q: int((q < 0.05).sum()))
    # BH runs within each (outcome, stratum) family, so that is the unit a survivor belongs to.
    families = perms.groupby(["permutation", "outcome", "stratum"])["q_value"].apply(
        lambda q: bool((q < 0.05).any())
    )
    out: dict[str, Any] = {
        "scheme": CALIBRATION_SCHEME,
        "note": (
            "The primary grid refitted under a permutation null, in which every nominal hit and"
            " every survivor is false by construction. 'share_with_a_survivor' is how often"
            " this design reports at least one association surviving correction when nothing"
            " is going on."
        ),
        "permutations": int(nominal.size),
        "estimates_per_permutation": round(len(perms) / nominal.size),
        "families_per_permutation": round(len(families) / nominal.size),
        "nominal_median": float(nominal.median()),
        "nominal_90_low": round(float(nominal.quantile(0.05)), 2),
        "nominal_90_high": round(float(nominal.quantile(0.95)), 2),
        "permutations_with_a_survivor": int((survivors > 0).sum()),
        "share_with_a_survivor": round(float((survivors > 0).mean()), 4),
        "family_survivor_rate": round(float(families.mean()), 4),
    }
    if summary is not None:
        overall = summary[(summary["group"] == "all") & (summary["scheme"] == CALIBRATION_SCHEME)]
        if len(overall) == 1:
            row = overall.iloc[0]
            out["hit_rate_05"] = round(float(row["hit_rate_05"]), 4)
            out["inflation"] = round(float(row["inflation"]), 4)
    return out


def m4_block(m4: pd.DataFrame) -> dict[str, Any]:
    """BKMR, split by whether the sampler actually converged.

    A model that failed its diagnostics is not a result. It is listed, with its R-hat and its
    effective sample size, under `did_not_converge`, and its estimate is not among the ones the
    reports may quote. Keeping both groups in one list is how a number that nobody should be
    reading ends up in a README.
    """
    # Older result files have no diagnostics. Rather than assume those models converged -- the
    # assumption that made this change necessary -- treat the fact as unknown and report it.
    if "converged" not in m4.columns:
        return {
            "models": len(m4),
            "diagnostics": "none: this file predates the convergence checks",
            "reportable": 0,
            "estimates": records(m4, M4_COLUMNS_LEGACY),
        }

    is_converged = strictly_true(m4["converged"])
    passed = m4[is_converged]
    failed = m4[~is_converged]
    return {
        "models": len(m4),
        "chains": int(m4["chains"].max()),
        "iterations": int(m4["iterations"].max()),
        "burn_in": int(m4["burn_in"].max()),
        "knots": int(m4["knots"].max()),
        "rule": (
            f"A model is reportable only if every monitored parameter has split R-hat <"
            f" {RHAT_LIMIT} and an effective sample size of at least {ESS_LIMIT} across chains."
            " Models that fail are listed under did_not_converge and their estimates are not"
            " quoted anywhere."
        ),
        "reportable": len(passed),
        "did_not_converge": len(failed),
        "worst_rhat": round(float(m4["rhat_max"].max()), 4),
        "lowest_ess": round(float(m4["ess_min"].min()), 1),
        # Surfaced because the gate skips a parameter that never moved, which makes a parameter
        # that *cannot* move completely silent. One was: an earlier version of r/m4_bkmr.R
        # monitored the exposure-response surface through fit$h.hat, which kmbayes leaves frozen
        # unless est.h = TRUE, and it showed up only as this count. Anything other than zero
        # here is a defect in the instrumentation, not a property of the model.
        "parameters_monitored": int(m4["parameters_monitored"].max()),
        "parameters_constant": int(m4["parameters_constant"].max()),
        # The diagnostic this replaced, so the two can be read against each other.
        "superseded_worst_half_gap_sd": round(float(m4["converge_gap_sd"].max()), 3),
        "estimates_reportable": records(passed, M4_COLUMNS),
        "estimates_did_not_converge": records(failed, M4_COLUMNS_NOT_REPORTABLE),
    }


def mixture_block(m3: pd.DataFrame) -> dict[str, Any]:
    return {
        "models": len(m3),
        "survive_bh": int((m3["q_value"] < 0.05).sum()),
        "nominally_significant": int((m3["p_value"] < 0.05).sum()),
        "estimates": records(
            m3.sort_values("p_value"),
            [
                "mixture",
                "outcome",
                "stratum",
                "n",
                "n_exposures",
                "pct_difference",
                "ci_low",
                "ci_high",
                "p_value",
                "q_value",
                "nonlinearity_p",
            ],
        ),
    }


def build_payload(results: Path = RESULTS, evidence: Path = EVIDENCE) -> dict[str, Any]:
    """Everything phase5.json holds, from the result files in `results`. Writes nothing."""
    detection = json.loads((evidence / "exposure_detection.json").read_text())
    m1 = read(results, "m1_single.csv")
    m3 = read(results, "m3_qgcomp.csv")
    if m1 is None or m3 is None:
        raise SystemExit("run r/m1_single.R and r/m3_qgcomp.R first")

    payload: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "samples": detection["samples"],
        "detection_tiers": {
            block: {
                tier: [r["analyte"] for r in rows if r["tier"] == tier]
                for tier in ("continuous", "binary", "descriptive")
            }
            for block, rows in detection["hormone_arm"].items()
        },
        "m1_single_chemical": m1_block(m1),
        "m3_qgcomp": mixture_block(m3),
    }

    mde = read(results, "mde.csv")
    if mde is not None:
        payload["minimum_detectable_effect"] = mde_block(mde)

    validation = json.loads((results / "validation.json").read_text())
    payload["validation"] = {
        "checks": len(validation["checks"]),
        "failed": sum(1 for c in validation["checks"] if not c["passed"]),
        "detail": validation["checks"],
    }

    controls_path = results / "controls.json"
    if controls_path.exists():
        controls = json.loads(controls_path.read_text())
        graded = [c for c in controls["checks"] if c["passed"] is not None]
        payload["controls"] = {
            "note": controls["note"],
            "graded": len(graded),
            "failed": sum(1 for c in graded if not c["passed"]),
            "reported_only": len(controls["checks"]) - len(graded),
            "detail": controls["checks"],
        }

    perms = read(results, f"permutation_{CALIBRATION_SCHEME}.csv")
    if perms is not None:
        payload["calibration"] = calibration_block(perms, read(results, "permutation_summary.csv"))

    sensitivity = read(results, "sensitivity_summary.csv")
    if sensitivity is not None:
        payload["sensitivity"] = records(
            sensitivity,
            [
                "sensitivity",
                "description",
                "n_estimates",
                "comparable",
                "median_abs_change_pct",
                "max_abs_change_pct",
                "sign_flips",
                "q_under_05",
            ],
        )
        all_sensitivity = read(results, "sensitivity.csv")
        if all_sensitivity is not None:
            flagged = all_sensitivity[all_sensitivity["q_value"] < 0.05]
            payload["sensitivity_survivors"] = records(
                flagged,
                [
                    "sensitivity",
                    "outcome",
                    "stratum",
                    "analyte",
                    "pct_difference",
                    "ci_low",
                    "ci_high",
                    "p_value",
                    "q_value",
                    "n",
                ],
            )

    thyroid = read(results, "thyroid.csv")
    if thyroid is not None:
        survivors = thyroid[thyroid["q_value"] < 0.05]
        payload["thyroid"] = {
            "estimates": len(thyroid),
            "survive_bh": len(survivors),
            "design_df": int(thyroid["design_df"].max()),
            "survivors": records(
                survivors,
                [
                    "sensitivity",
                    "outcome",
                    "stratum",
                    "analyte",
                    "pct_difference",
                    "ci_low",
                    "ci_high",
                    "p_value",
                    "q_value",
                    "n",
                ],
            ),
        }

    sunscreen = read(results, "sunscreen_bp3.csv")
    if sunscreen is not None:
        overall = sunscreen[(sunscreen["group"] == "overall")]
        by_sex = sunscreen[(sunscreen["group"] == "sex") & (sunscreen["percentile"] == "P50")]
        payload["sunscreen_bp3"] = {
            "n_measured": int(overall["n"].max()),
            "percentiles": records(
                overall, ["measure", "percentile", "estimate", "ci_low", "ci_high"]
            ),
            "median_by_sex": records(
                by_sex, ["measure", "level", "estimate", "ci_low", "ci_high", "n"]
            ),
            "fda_threshold_comparison": "not made: see docs/analysis_plan_deviations.md C13",
        }

    m2 = read(results, "m2_wqs.csv")
    if m2 is not None:
        payload["m2_wqs"] = {
            "fits": len(m2),
            "holdouts": int(m2["holdouts"].max()),
            "survive_bh": int((m2["q_value"] < 0.05).sum()),
            # A WQS index is constrained to a direction when its weights are built, but the
            # reported model is fitted on held-out rows without that constraint, so its estimate
            # can come back with the opposite sign. That is evidence against the constrained
            # direction, and it is counted rather than hidden.
            "estimates_contradicting_their_direction": int(
                (
                    ((m2["direction"] == "negative") & (m2["pct_difference"] > 0))
                    | ((m2["direction"] == "positive") & (m2["pct_difference"] < 0))
                ).sum()
            ),
            "estimates": records(
                m2.sort_values("p_value_holdout"),
                [
                    "mixture",
                    "outcome",
                    "stratum",
                    "direction",
                    "pct_difference",
                    "ci_low",
                    "ci_high",
                    "p_value_holdout",
                    "q_value",
                    "holdout_sd",
                    "n",
                ],
            ),
        }

    m4 = read(results, "m4_bkmr.csv")
    if m4 is not None:
        payload["m4_bkmr"] = m4_block(m4)

    missing = [
        name
        for name, key in (
            ("M2 (WQS)", "m2_wqs"),
            ("M4 (BKMR)", "m4_bkmr"),
            ("minimum detectable effect", "minimum_detectable_effect"),
            ("positive and negative controls", "controls"),
            ("permutation calibration", "calibration"),
        )
        if key not in payload
    ]
    payload["incomplete"] = missing
    return payload


def main() -> None:
    payload = build_payload()
    missing = payload["incomplete"]
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "phase5.json").write_text(json.dumps(payload, indent=2) + "\n")
    print(
        f"wrote docs/evidence/phase5.json"
        f" ({payload['m1_single_chemical']['estimates']} M1 estimates,"
        f" {payload['m3_qgcomp']['models']} qgcomp models)"
    )
    if missing:
        print("still running: " + ", ".join(missing))


if __name__ == "__main__":
    main()
