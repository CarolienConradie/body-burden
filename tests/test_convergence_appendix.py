"""docs/convergence.md carries a hand-written table of all 18 BKMR models.

It is the document a reader uses to decide which M4 estimates are worth anything, and every
figure in it was typed from `data/results/m4_bkmr.csv` by hand. Hand-copied tables drift: a rerun
changes a number, the prose is updated, one cell of the table is not. This reads both and
compares them field by field.

Local only, like the other checks against real results: the file it reads is git-ignored, so this
skips in CI.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
APPENDIX = ROOT / "docs" / "convergence.md"
RESULTS = ROOT / "data" / "results" / "m4_bkmr.csv"

# The appendix names outcomes the way a reader does; the result file uses the model's terms.
OUTCOME_NAMES = {"ln_TT": "testosterone", "ln_E2": "estradiol", "ln_SHBG": "SHBG"}
# Bold and the typographic minus are presentation, and the minus is not the ASCII one.
MARKUP = re.compile(r"[*`]")


def table_rows() -> list[list[str]]:
    lines = APPENDIX.read_text().split("\n")
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in lines
        if line.startswith(("| serum |", "| urinary |"))
    ]


def number(text: str) -> float:
    return float(MARKUP.sub("", text).replace("\u2212", "-").replace("+", ""))


def test_the_appendix_lists_every_model_in_the_grid() -> None:
    if not RESULTS.exists():
        pytest.skip("no results here: run `make analysis-slow`")
    assert len(table_rows()) == len(pd.read_csv(RESULTS))


def test_every_figure_in_the_table_matches_the_results_file() -> None:
    if not RESULTS.exists():
        pytest.skip("no results here: run `make analysis-slow`")
    m4 = pd.read_csv(RESULTS)
    by_cell = {(r.mixture, OUTCOME_NAMES[r.outcome], r.stratum): r for r in m4.itertuples()}

    mismatches = []
    for row in table_rows():
        mixture, outcome, stratum, n, est, _interval, rhat, ess, worst, reportable = row
        cell = by_cell.get((mixture, outcome, stratum))
        if cell is None:
            mismatches.append(f"{mixture}/{outcome}/{stratum} is not in the results file")
            continue
        for field, in_doc, in_file in (
            ("n", int(n), int(cell.n)),
            ("estimate", number(est), round(cell.est_75_vs_50, 3)),
            ("rhat", number(rhat), round(cell.rhat_max, 3)),
            ("ess", number(ess), float(round(cell.ess_min))),
            ("worst parameter", MARKUP.sub("", worst), cell.worst_parameter),
            ("reportable", reportable.startswith("yes"), bool(cell.converged)),
        ):
            if in_doc != in_file:
                mismatches.append(
                    f"{mixture}/{outcome}/{stratum} {field}: table says {in_doc!r},"
                    f" the results file says {in_file!r}"
                )
    assert not mismatches, "\n".join(mismatches)


def test_an_interval_is_printed_only_for_a_model_that_converged() -> None:
    """The point of the appendix: you do not read an interval off a sampler that did not settle.

    This needs no results file -- it is a property of the table itself.
    """
    for row in table_rows():
        interval, reportable = row[5], row[9]
        has_interval = interval not in {"", "—"}
        assert has_interval == reportable.startswith("yes"), (
            f"{row[0]}/{row[1]}/{row[2]}: interval {interval!r} with reportable {reportable!r}"
        )
