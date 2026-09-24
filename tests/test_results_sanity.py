"""Every published statistic has to be a possible statistic.

This exists because it didn't: the first WQS run wrote a p-value of -0.0499 into a results file,
because gWQS reports no p-value for a repeated-holdout fit and the reporting code was reading the
interval's upper bound as one (C18). Nothing in the pipeline objected. These checks run over
whatever result files exist, so any model that starts writing impossible numbers fails loudly.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

RESULTS = Path(__file__).resolve().parents[1] / "data" / "results"
PROBABILITY_COLUMNS = ("p_value", "p_value_holdout", "q_value", "nonlinearity_p", "max_pip", "PIP")
INTERVAL_TRIPLES = (
    ("pct_difference", "ci_low", "ci_high"),
    ("est_75_vs_50", "ci_low", "ci_high"),
    ("estimate", "ci_low", "ci_high"),
    ("psi_boot", "ci_low_boot", "ci_high_boot"),
)


def result_files() -> list[Path]:
    return sorted(RESULTS.glob("*.csv")) if RESULTS.exists() else []


@pytest.fixture(scope="module")
def tables() -> dict[str, pd.DataFrame]:
    files = result_files()
    if not files:
        pytest.skip("no results yet: run `make analysis`")
    return {path.name: pd.read_csv(path) for path in files}


def test_probabilities_are_probabilities(tables: dict[str, pd.DataFrame]) -> None:
    for name, table in tables.items():
        for column in PROBABILITY_COLUMNS:
            if column not in table:
                continue
            values = table[column].dropna()
            assert ((values >= 0) & (values <= 1)).all(), (
                f"{name}: {column} outside [0, 1] — min {values.min()}, max {values.max()}"
            )


def test_intervals_bracket_their_estimate(tables: dict[str, pd.DataFrame]) -> None:
    for name, table in tables.items():
        for estimate, low, high in INTERVAL_TRIPLES:
            if not {estimate, low, high} <= set(table.columns):
                continue
            rows = table[[estimate, low, high]].dropna()
            if rows.empty:
                continue
            assert (rows[low] <= rows[high]).all(), f"{name}: {low} above {high}"
            inside = (rows[low] <= rows[estimate]) & (rows[estimate] <= rows[high])
            assert inside.all(), (
                f"{name}: {estimate} outside its own interval in {(~inside).sum()} rows"
            )


def test_sample_sizes_are_positive(tables: dict[str, pd.DataFrame]) -> None:
    for name, table in tables.items():
        if "n" not in table:
            continue
        values = table["n"].dropna()
        assert (values > 0).all(), f"{name}: non-positive n"


def test_q_values_are_never_smaller_than_their_p_values(tables: dict[str, pd.DataFrame]) -> None:
    # Benjamini-Hochberg only ever moves a p-value up.
    for name, table in tables.items():
        for p_column in ("p_value", "p_value_holdout"):
            if not {p_column, "q_value"} <= set(table.columns):
                continue
            rows = table[[p_column, "q_value"]].dropna()
            assert (rows["q_value"] >= rows[p_column] - 1e-9).all(), (
                f"{name}: a q-value came out below its p-value"
            )


def test_percent_differences_are_finite_and_sane(tables: dict[str, pd.DataFrame]) -> None:
    # A doubling of exposure moving a hormone by more than 100-fold would be a parsing error,
    # not a finding.
    for name, table in tables.items():
        if "pct_difference" not in table:
            continue
        values = table["pct_difference"].dropna()
        assert values.notna().all() and (values.abs() < 10_000).all(), (
            f"{name}: implausible percent difference, max |value| {values.abs().max()}"
        )
