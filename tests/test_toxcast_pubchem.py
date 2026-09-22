"""Parsing ToxCast's PubChem-format workbooks."""

from __future__ import annotations

import io

import pandas as pd
import pytest

from body_burden.ingest import toxcast_pubchem as tp

HEADER = [
    "PUBCHEM_RESULT_TAG",
    "PUBCHEM_EXT_DATASOURCE_REGID",
    "PUBCHEM_ACTIVITY_OUTCOME",
    "PUBCHEM_ACTIVITY_URL",
    "AC50",
    "HITC",
    "BMD",
]
URL = "https://comptox.epa.gov/dashboard/chemical/invitrodb/"


def workbook(rows: list[list[object]], header: list[str] = HEADER) -> bytes:
    """A Results sheet laid out like EPA's: header row, five description rows, then data."""
    described = [header] + [
        [tag]
        for tag in (
            "RESULT_TYPE",
            "RESULT_DESCR",
            "RESULT_UNIT",
            "RESULT_ATTR_CONC_MICROMOL",
            "RESULT_IS_ACTIVE_CONCENTRATION",
        )
    ]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        pd.DataFrame(described + rows).to_excel(w, sheet_name="Results", header=False, index=False)
    return buf.getvalue()


def test_parses_samples_after_the_description_rows() -> None:
    data = workbook(
        [
            [1, "SPID1", 2, URL + "DTXSID7020182", 0.16, 0.99, 0.05],
            [2, "SPID2", 1, URL + "DTXSID3022405", None, 0.1, None],
        ]
    )
    df = tp.parse_workbook("pubchem_invitrodb_v4_3/invitrodb_v4.3_aeid788_for_pubchem.xlsx", data)
    assert df["aeid"].tolist() == [788, 788]
    assert df["dtxsid"].tolist() == ["DTXSID7020182", "DTXSID3022405"]
    assert df["hitc"].tolist() == [0.99, 0.1]
    assert df["ac50_um"].isna().tolist() == [False, True]
    assert pd.api.types.is_float_dtype(df["ac50_um"])
    assert pd.api.types.is_float_dtype(df["pubchem_outcome"])


def test_changed_columns_fail_loudly() -> None:
    header = ["PUBCHEM_RESULT_TAG", "SID", "OUTCOME", "URL", "AC50", "HITC", "BMD"]
    data = workbook([[1, "S", 1, URL + "DTXSID1", 1, 0.5, 1]], header=header)
    with pytest.raises(ValueError, match="columns changed"):
        tp.parse_workbook("invitrodb_v4.3_aeid1_for_pubchem.xlsx", data)


def test_file_name_must_carry_the_aeid() -> None:
    with pytest.raises(ValueError, match="no aeid"):
        tp.parse_workbook("results.xlsx", workbook([]))
