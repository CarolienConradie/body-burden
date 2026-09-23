"""NHANES derivations: menopausal status, drug exclusions, LOD flags, molar and isomer sums."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from body_burden.nhanes import analytic as a


def s(*values: object) -> pd.Series:
    return pd.Series(values, dtype="float")


def test_menopausal_status_follows_plan_section_3() -> None:
    # regular periods | no periods, menopause | no periods, hysterectomy, 45y, ovaries kept |
    # ovaries removed while having periods | unknown answer at 60 | unknown answer at 40
    rhq031 = s(1, 2, 2, 1, 9, 9)
    rhd043 = s(np.nan, 7, 3, np.nan, np.nan, np.nan)
    rhq305 = s(2, 2, 2, 1, np.nan, np.nan)
    age = s(35, 58, 45, 44, 60, 40)
    status = a.menopausal_status(rhq031, rhd043, rhq305, age)
    assert status.tolist() == ["pre", "post", "unknown", "post", "post", "unknown"]
    kept = a.hysterectomy_ovaries_kept(rhq031, rhd043, rhq305, age)
    assert kept.tolist() == [False, False, True, False, False, False]


def test_hysterectomy_at_or_over_55_is_postmenopausal() -> None:
    status = a.menopausal_status(s(2), s(3), s(2), s(56))
    assert status.tolist() == ["post"]


def test_drug_matching_is_whole_word_per_component() -> None:
    rx = pd.Series(
        [
            "ETHINYL ESTRADIOL; NORETHINDRONE",
            "ESTRADIOL",
            "LEVOTHYROXINE",
            "TESTOSTERONE CYPIONATE",
            "PROTESTOSTERONE",
            None,
        ]
    )
    got = a.drug_matches(rx, ["estradiol", "ethinyl estradiol", "norethindrone", "testosterone"])
    assert got.tolist() == [True, True, False, True, False, False]


def test_lod_flag_columns() -> None:
    assert a.lod_flag_column("URXBP3") == "URDBP3LC"
    assert a.lod_flag_column("LBXPFHS") == "LBDPFHSL"
    assert a.lod_flag_column("SSNPFOA") == "SDNPFOAL"


def test_detected_uses_the_comment_code_and_keeps_missing() -> None:
    df = pd.DataFrame({"URXBP3": [5.0, 0.28, np.nan], "URDBP3LC": [0, 1, np.nan]})
    assert a.detected(df, "URXBP3").tolist() == [True, False, pd.NA]


def test_molar_sum_and_its_detection() -> None:
    df = pd.DataFrame(
        {
            "URXMHP": [2.78, 0.5, np.nan],
            "URDMHPLC": [0, 1, np.nan],
            "URXMHH": [29.4, 0.3, 1.0],
            "URDMHHLC": [0, 1, 0],
        }
    )
    total, det = a.molar_sum(df, {"URXMHP": 278.0, "URXMHH": 294.0})
    assert total.iloc[0] == pytest.approx(2.78 / 278 + 29.4 / 294)
    assert np.isnan(total.iloc[2])  # a missing component makes the sum missing
    assert det.tolist() == [True, False, pd.NA]


def test_isomer_sum() -> None:
    df = pd.DataFrame(
        {"LBXNFOA": [1.0, 0.07], "LBDNFOAL": [0, 1], "LBXBFOA": [0.1, 0.07], "LBDBFOAL": [1, 1]}
    )
    total, det = a.isomer_sum(df, a.PFOA_ISOMERS)
    assert total.tolist() == pytest.approx([1.1, 0.14])
    assert det.tolist() == [True, False]
