"""The published evidence files have to hold possible statistics, and CI has to check them.

tests/test_results_sanity.py applies these rules to the result CSVs, but those live in the
git-ignored data/ folder, so in CI it always skips. These tests apply the same rules to the
committed JSON that the reports, the README and the explorer quote, so the published numbers are
checked on every push, not only on the machine that produced them.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "evidence"
FILES = ("phase5.json", "method_comparison.json", "resolution_test.json", "resolution_dev.json")
PROBABILITIES = frozenset(
    {"p_value", "p_value_holdout", "q_value", "nonlinearity_p", "max_pip", "PIP", "smallest_q"}
)
# (estimate, low, high) as separate keys, and (estimate, [low, high]) as a pair.
INTERVALS = (
    ("pct_difference", "ci_low", "ci_high"),
    ("est_75_vs_50", "ci_low", "ci_high"),
    ("estimate", "ci_low", "ci_high"),
)
PAIRED = (("pct_difference", "ci"), ("estimate_sd", "ci_sd"), ("estimate", "ci95"))


def number(value: Any) -> float | None:
    """A finite number, or None for anything that isn't one (missing, NaN, text)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return None if math.isnan(value) else float(value)


def records(node: Any, path: str = "$") -> Iterator[tuple[str, dict[str, Any]]]:
    if isinstance(node, dict):
        yield path, node
        for key, value in node.items():
            yield from records(value, f"{path}.{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from records(value, f"{path}[{i}]")


def brackets(path: str, estimate: float | None, low: Any, high: Any) -> list[str]:
    lo, hi = number(low), number(high)
    if estimate is None or lo is None or hi is None:
        return []
    if lo > hi:
        return [f"{path}: interval low {lo} above high {hi}"]
    if not lo <= estimate <= hi:
        return [f"{path}: estimate {estimate} outside its own interval [{lo}, {hi}]"]
    return []


def problems(document: Any) -> list[str]:
    """Every impossible statistic anywhere in a JSON document, with where it is."""
    found: list[str] = []
    for path, record in records(document):
        for key in PROBABILITIES & record.keys():
            value = number(record[key])
            if value is not None and not 0 <= value <= 1:
                found.append(f"{path}.{key} = {value} is not a probability")
        for estimate, low, high in INTERVALS:
            if {estimate, low, high} <= record.keys():
                found += brackets(path, number(record[estimate]), record[low], record[high])
        for estimate, interval in PAIRED:
            pair = record.get(interval)
            if estimate in record and isinstance(pair, list) and len(pair) == 2:
                found += brackets(path, number(record[estimate]), pair[0], pair[1])
        q = number(record.get("q_value"))
        for p_key in ("p_value", "p_value_holdout"):
            p = number(record.get(p_key))
            if p is not None and q is not None and q < p - 1e-9:
                found.append(f"{path}: q_value {q} below {p_key} {p}")
    return found


def load(name: str) -> Any:
    path = EVIDENCE / name
    assert path.exists(), f"published evidence file missing: {path}"
    return json.loads(path.read_text())


# --- the checker catches what it exists to catch ----------------------------------------------


def test_checker_catches_the_negative_p_value_that_was_once_published() -> None:
    # C18: the first WQS run wrote p = -0.0499 because column 4 was read as a p-value.
    assert problems({"m2": [{"p_value_holdout": -0.0499, "q_value": 0.1}]})


def test_checker_catches_an_estimate_outside_its_interval() -> None:
    assert problems({"pct_difference": 5.0, "ci": [-1.0, 2.0]})
    assert problems({"est_75_vs_50": 0.5, "ci_low": 0.6, "ci_high": 0.9})


def test_checker_catches_a_q_value_below_its_p_value() -> None:
    assert problems({"p_value": 0.04, "q_value": 0.01})


def test_checker_ignores_missing_values() -> None:
    assert problems({"p_value": None, "q_value": float("nan"), "ci": [None, None]}) == []


# --- the published files ----------------------------------------------------------------------


@pytest.mark.parametrize("name", FILES)
def test_published_statistics_are_possible(name: str) -> None:
    found = problems(load(name))
    assert not found, f"{name}:\n" + "\n".join(found[:20])


def test_m1_summary_agrees_with_itself() -> None:
    m1 = load("phase5.json")["m1_single_chemical"]
    assert m1["expected_by_chance"] == pytest.approx(0.05 * m1["primary_estimates"])
    assert m1["survive_bh"] <= m1["nominally_significant"] <= m1["primary_estimates"]
    # Nothing survives exactly when even the smallest q-value is at or above 0.05.
    assert (m1["survive_bh"] == 0) == (m1["smallest_q"] >= 0.05)


@pytest.mark.parametrize(("block", "count"), [("m3_qgcomp", "models"), ("m2_wqs", "fits")])
def test_mixture_survivor_counts_match_their_rows(block: str, count: str) -> None:
    summary = load("phase5.json")[block]
    rows = summary["estimates"]
    assert len(rows) == summary[count]
    assert sum(r["q_value"] < 0.05 for r in rows) == summary["survive_bh"]


def test_bkmr_summary_matches_its_rows() -> None:
    """The two lists have to account for the whole grid, and the headline numbers for both.

    M4's block is split in two because 13 of its 18 models failed their diagnostics and their
    estimates are not quotable. A split like that is only as good as its arithmetic: a model
    dropped from both lists, or a worst-case figure computed over the reportable half only,
    would understate exactly what the convergence appendix exists to state.
    """
    m4 = load("phase5.json")["m4_bkmr"]
    passed = m4["estimates_reportable"]
    failed = m4["estimates_did_not_converge"]

    assert len(passed) == m4["reportable"]
    assert len(failed) == m4["did_not_converge"]
    assert len(passed) + len(failed) == m4["models"]

    everything = passed + failed
    assert max(r["rhat_max"] for r in everything) == pytest.approx(m4["worst_rhat"], abs=1e-3)
    assert min(r["ess_min"] for r in everything) == pytest.approx(m4["lowest_ess"], abs=1e-1)
    assert max(r["converge_gap_sd"] for r in everything) == pytest.approx(
        m4["superseded_worst_half_gap_sd"], abs=1e-3
    )


def test_the_convergence_rule_in_the_evidence_file_partitions_the_two_lists() -> None:
    """Every reportable model passes the stated rule, and every other one fails it.

    The rule is quoted in the file as prose, so nothing stops the prose and the split drifting
    apart. This reads the thresholds out of that prose and applies them to all 18 rows.
    """
    m4 = load("phase5.json")["m4_bkmr"]
    rhat_limit = float(re.search(r"split R-hat < ([\d.]+)", m4["rule"]).group(1))
    ess_limit = float(re.search(r"effective sample size of at least (\d+)", m4["rule"]).group(1))

    for row in m4["estimates_reportable"]:
        assert row["rhat_max"] < rhat_limit, row
        assert row["ess_min"] >= ess_limit, row
    for row in m4["estimates_did_not_converge"]:
        assert row["rhat_max"] >= rhat_limit or row["ess_min"] < ess_limit, row


def test_no_interval_is_published_for_a_model_that_did_not_converge() -> None:
    """An interval is the thing you are not entitled to read off a sampler that did not settle."""
    m4 = load("phase5.json")["m4_bkmr"]
    for row in m4["estimates_reportable"]:
        assert "ci_low" in row and "ci_high" in row, row
    for row in m4["estimates_did_not_converge"]:
        assert "ci_low" not in row and "ci_high" not in row, row


def test_thyroid_survivors_match_the_count() -> None:
    thyroid = load("phase5.json")["thyroid"]
    assert len(thyroid["survivors"]) == thyroid["survive_bh"]
    assert all(r["q_value"] < 0.05 for r in thyroid["survivors"])


def test_known_answer_checks_are_counted_honestly() -> None:
    validation = load("phase5.json")["validation"]
    assert len(validation["detail"]) == validation["checks"]
    assert sum(not d["passed"] for d in validation["detail"]) == validation["failed"]


def test_the_calibration_the_readme_quotes_is_in_the_evidence() -> None:
    """'A median of 11' and '52% of runs' were once typed from what permute.R printed. They are
    now read from phase5.json, and the README must say what that file says."""
    evidence = load("phase5.json")
    c = evidence["calibration"]
    assert c["estimates_per_permutation"] == evidence["m1_single_chemical"]["primary_estimates"]
    assert c["permutations_with_a_survivor"] / c["permutations"] == pytest.approx(
        c["share_with_a_survivor"], abs=1e-4
    )
    assert c["nominal_90_low"] <= c["nominal_median"] <= c["nominal_90_high"]
    readme = " ".join((EVIDENCE.parents[1] / "README.md").read_text().split())
    assert f"median of **{c['nominal_median']:.0f}** nominal" in readme
    interval = f"{c['nominal_90_low']:.0f}\N{EN DASH}{c['nominal_90_high']:.0f}"
    assert f"(90% of runs: {interval})" in readme
    assert f"in {100 * c['share_with_a_survivor']:.0f}% of runs" in readme
