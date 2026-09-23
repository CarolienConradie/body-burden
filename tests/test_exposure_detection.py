"""The detection rule, and the invariants the analytic tables have to satisfy.

The data tests are skipped when the derived tables haven't been built, so a fresh clone still
runs green; CI builds them first.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from scripts.exposure_detection import tier

from body_burden.nhanes import analytic
from body_burden.nhanes.assets import G_PHENOLS, PHENOLS, PHTHALATES, with_flags

ROOT = Path(__file__).resolve().parents[1]
ANALYTIC = ROOT / "data" / "derived" / "nhanes_analytic" / "nhanes_analytic.parquet"
THYROID = ROOT / "data" / "derived" / "nhanes_thyroid" / "nhanes_thyroid.parquet"


def test_tier_boundaries_follow_the_plan() -> None:
    assert tier(0.9999) == "continuous"
    assert tier(0.70) == "continuous"  # the rule is >= 70%, so the boundary is continuous
    assert tier(0.6999) == "binary"
    assert tier(0.30) == "binary"
    assert tier(0.2999) == "descriptive"
    assert tier(0.0) == "descriptive"


def test_exposure_lists_partition_the_urinary_analytes() -> None:
    # Every analyte in the plan's urinary mixture is fetched from exactly one NHANES file.
    assert set(PHENOLS) | set(PHTHALATES) == set(analytic.URINARY) | set(analytic.DEHP_METABOLITES)
    assert not set(PHENOLS) & set(PHTHALATES)
    # The 2011-12 phenol list can only contain analytes that cycle actually measured.
    assert set(G_PHENOLS) <= set(PHENOLS)


def test_with_flags_pairs_every_value_column_with_its_comment_column() -> None:
    columns = with_flags(["URXBP3", "LBXPFHS"]).split(", ")
    assert set(columns) == {"URXBP3", "URDBP3LC", "LBXPFHS", "LBDPFHSL"}


@pytest.fixture(scope="module")
def sample() -> pd.DataFrame:
    if not ANALYTIC.exists():
        pytest.skip("run `make nhanes-analytic` first")
    return pd.read_parquet(ANALYTIC)


def test_one_row_per_participant_per_cycle(sample: pd.DataFrame) -> None:
    assert not sample.duplicated(["cycle", "SEQN"]).any()


def test_pooled_weight_is_half_the_cycle_weight(sample: pd.DataFrame) -> None:
    weighted = sample[sample["WTSB2YR"].notna()]
    assert (weighted["wt_pooled"] * 2 - weighted["WTSB2YR"]).abs().max() < 1e-6


def test_analytic_sample_obeys_its_own_definition(sample: pd.DataFrame) -> None:
    included = sample[sample["in_analytic_sample"]]
    assert (included["RIDAGEYR"] >= 20).all()
    assert (included["WTSB2YR"] > 0).all()
    assert not included["excluded"].any()
    assert included[["LBXTST", "LBXEST", "LBXSHBG"]].notna().any(axis=1).all()


def test_every_included_participant_has_a_stratum(sample: pd.DataFrame) -> None:
    strata = sample.loc[sample["in_analytic_sample"], "stratum"]
    assert strata.notna().all()
    assert set(strata) <= {"men", "premenopausal", "postmenopausal", "women_unknown_status"}
    # Men are never given a menopausal stratum, and women are never counted as men.
    men = sample[sample["in_analytic_sample"] & (sample["RIAGENDR"] == 1)]
    assert set(men["stratum"]) == {"men"}


def test_serum_pfas_are_present_only_where_they_were_measured(sample: pd.DataFrame) -> None:
    # PFOA and PFOS as isomers exist in 2015-16 only; the 2013-14 surplus columns are the reverse.
    assert sample.loc[sample["cycle"] == "H", "PFOA"].notna().sum() == 0
    assert sample.loc[sample["cycle"] == "I", "PFOA"].notna().sum() > 0
    assert sample.loc[sample["cycle"] == "I", "PFOA_ss"].notna().sum() == 0
    assert sample.loc[sample["cycle"] == "H", "PFOA_ss"].notna().sum() > 0


def test_sum_dehp_is_missing_when_a_metabolite_is_missing(sample: pd.DataFrame) -> None:
    components = list(analytic.DEHP_METABOLITES)
    any_missing = sample[components].isna().any(axis=1)
    assert sample.loc[any_missing, "sumDEHP"].isna().all()
    assert sample.loc[~any_missing, "sumDEHP"].notna().all()
    # micromol/L from ng/mL over g/mol: the sum must be far below the ng/mL values it came from.
    present = sample.loc[~any_missing]
    assert (present["sumDEHP"] < present[components].sum(axis=1)).all()


def test_detection_flags_never_contradict_a_missing_measurement(sample: pd.DataFrame) -> None:
    for column in [*analytic.URINARY, "sumDEHP"]:
        flag = sample[column + "_detected"]
        assert flag[sample[column].isna()].isna().all(), column


def test_thyroid_table_excludes_who_it_says_it_excludes() -> None:
    if not THYROID.exists():
        pytest.skip("run `make nhanes-analytic` first")
    thyroid = pd.read_parquet(THYROID)
    included = thyroid[thyroid["in_analytic_sample"]]
    assert not included["antibody_positive"].any()
    assert not included["uses_thyroid_drug"].any()
    assert not included["excl_pregnant"].any()
    assert (included["RIDAGEYR"] >= 20).all()
