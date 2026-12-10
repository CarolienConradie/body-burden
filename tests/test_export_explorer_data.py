"""The explorer's findings panel and question pages are filled from human_findings(). Its
numbers are substituted into prose a person wrote, so the prose's fixed words have to stay true
whatever the numbers turn out to be."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from scripts.export_explorer_data import WITHHELD, human_findings, public_query

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence"


def m1_row(outcome: str, analyte: str, tier: str, pct: float, q: float) -> dict[str, Any]:
    scale = "per doubling" if tier == "continuous" else "detected vs not"
    return {
        "outcome": outcome,
        "analyte": analyte,
        "tier": tier,
        "scale": scale,
        "stratum": "premenopausal",
        "pct_difference": pct,
        "q_value": q,
    }


@pytest.fixture
def results(tmp_path: Path) -> Path:
    out = tmp_path / "results"
    out.mkdir()
    pd.DataFrame(
        [
            # The largest effect of all is a detected-vs-not exposure on SHBG, which the
            # page's "per doubling" and "against estradiol" would misdescribe.
            m1_row("ln_SHBG", "BPF", "binary", 40.0, 0.5),
            m1_row("ln_E2", "PFNA", "continuous", -13.0955, 0.2152),
            m1_row("ln_TT", "BPA", "continuous", 5.0, 0.9),
            m1_row("ln_FAI", "TCS", "continuous", 60.0, 0.9),  # secondary outcome
        ]
    ).to_csv(out / "m1_single.csv", index=False)
    return out


def test_biggest_effect_is_a_primary_per_doubling_estimate(results: Path, tmp_path: Path) -> None:
    found = human_findings(EVIDENCE, results, tmp_path / "derived")
    assert found["biggest_analyte"] == "PFNA"
    assert found["biggest_pct"] == -13.1
    assert found["biggest_q"] == 0.22


def test_biggest_effect_names_its_hormone(results: Path, tmp_path: Path) -> None:
    assert human_findings(EVIDENCE, results, tmp_path / "derived")["biggest_outcome"] == "estradiol"


def test_contraception_figures_take_their_direction_from_the_sign(
    results: Path, tmp_path: Path
) -> None:
    derived = tmp_path / "derived"
    (derived / "contraception").mkdir(parents=True)
    pd.DataFrame({"SEQN": [1, 2, 3]}).to_csv(
        derived / "contraception" / "contraception_flags.csv", index=False
    )
    pd.DataFrame(
        [
            {
                "outcome": o,
                "pct_difference": pct,
                "pct_ci_low": pct - 5,
                "pct_ci_high": pct + 5,
                "n_on_medication": 84,
                "n_not_on_medication": 795,
            }
            for o, pct in (("ln_E2", -79.25), ("ln_SHBG", 120.4), ("ln_TT", -1.49))
        ]
    ).to_csv(results / "contraception.csv", index=False)
    found = human_findings(EVIDENCE, results, derived)
    assert (found["e2_dir"], found["shbg_dir"], found["tt_dir"]) == ("lower", "higher", "lower")
    assert (found["e2_pct"], found["e2_abs"]) == (-79.2, 79.2)
    assert found["contraception_n_women"] == 879
    assert found["contraception_flagged"] == 3


def test_core_numbers_come_from_the_committed_evidence_alone(tmp_path: Path) -> None:
    found = human_findings(EVIDENCE, tmp_path / "no-results", tmp_path / "no-derived")
    phase5 = json.loads((EVIDENCE / "phase5.json").read_text())
    assert found["estimates"] == phase5["m1_single_chemical"]["primary_estimates"]
    assert found["survive_correction"] == phase5["m1_single_chemical"]["survive_bh"]
    assert found["participants"] == phase5["samples"]["hormone_urinary_2013_16"]
    assert "biggest_analyte" not in found and "e2_pct" not in found


def test_every_placeholder_in_the_question_pages_has_a_value() -> None:
    """Local only: the contraception and M1 figures come from git-ignored results."""
    if not (ROOT / "data" / "results" / "contraception.csv").exists():
        pytest.skip("no results here: run `make analysis` and `make contraception`")
    found = set(human_findings())
    page = (ROOT / "explorer" / "index.html").read_text()
    words_block = page.split("const words = {", 1)[1].split("};", 1)[0]
    derived_in_page = set(re.findall(r"(\w+):", words_block))
    # The page fills exactly these fields (index.html, `fill`); the file's own note is not one.
    doc = json.loads((ROOT / "explorer" / "questions.json").read_text())
    filled = [
        text
        for q in doc["questions"]
        for text in (q["summary"], q["bottom_line"], *(s["body"] for s in q["sections"]))
    ]
    placeholders = {name for text in filled for name in re.findall(r"\{(\w+)\}", text)}
    assert placeholders - found - derived_in_page == set()


def test_the_detectable_effect_bounds_come_from_the_committed_evidence(tmp_path: Path) -> None:
    found = human_findings(EVIDENCE, tmp_path / "no-results", tmp_path / "no-derived")
    mde = json.loads((EVIDENCE / "phase5.json").read_text())["minimum_detectable_effect"]
    hormone_cells = [c for c in mde["by_cell"] if c["arm"] == "hormones"]
    assert found["mde_best_pct"] == hormone_cells[0]["median_corrected_pct"]
    assert found["mde_worst_pct"] == hormone_cells[-1]["median_corrected_pct"]
    # The panel talks about sex hormones, so it must take the hormone arm's own count. The
    # overall total includes the thyroid arm's one powered estimate, which would make the
    # sentence read "1 estimate was large enough" about a grid where none was.
    assert found["mde_powered"] == mde["powered_for_observed_effect_by_arm"]["hormones"]
    assert found["mde_powered"] == 0
    assert mde["powered_for_observed_effect"] == 1
    assert found["mde_estimates"] == mde["hormone_arm_estimates"]
    # The panel's prose says the first is the best-powered group and the last the weakest, so
    # the order the evidence file hands over has to be the order the sentence assumes.
    assert found["mde_best_pct"] < found["mde_worst_pct"]
    # The thyroid arm has its own, much smaller thresholds; mixing them into a sentence about
    # sex hormones would understate what the hormone arm actually ruled out.
    assert all(c["arm"] == "hormones" for c in hormone_cells)


def test_the_panel_drops_the_bound_rather_than_inventing_one(tmp_path: Path) -> None:
    """An older evidence file has no MDE block. The panel must omit the claim, not guess it."""
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    phase5 = json.loads((EVIDENCE / "phase5.json").read_text())
    del phase5["minimum_detectable_effect"]
    (evidence / "phase5.json").write_text(json.dumps(phase5))
    found = human_findings(evidence, tmp_path / "no-results", tmp_path / "no-derived")
    assert "mde_best_pct" not in found
    assert "mde_powered" not in found
    assert found["estimates"] == phase5["m1_single_chemical"]["primary_estimates"]


def test_public_query_empties_withheld_columns_and_drops_rows_left_with_nothing() -> None:
    import duckdb

    con = duckdb.connect()
    con.execute(
        """create table regulation as select * from (values
            ('DTX1', 'II', 12::bigint, 3::bigint, 'one'),
            ('DTX2', null, 40::bigint, 9::bigint, 'only in California'),
            ('DTX3', 'V', null::bigint, null::bigint, null::varchar)
        ) t(dtxsid, eu_annex, cscp_products, cscp_companies, cscp_chemical_name)"""
    )
    rows = con.execute(public_query("regulation", "select * from regulation")).fetchall()
    # DTX2 was known only from the withheld reports, so it goes; the others keep their EU status.
    assert rows == [("DTX1", "II", None, None, None), ("DTX3", "V", None, None, None)]
    columns = [d[0] for d in con.description]
    assert set(WITHHELD["regulation"].columns) <= set(columns)


def test_public_query_leaves_other_exports_alone() -> None:
    assert public_query("products", "select 1") == "select 1"
