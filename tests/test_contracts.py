"""Raw-layer data contracts must reject the upstream breakages we can foresee."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pandera.errors
import pytest

from body_burden import contracts


@pytest.mark.parametrize(
    ("col", "expected"),
    [
        ("URDBP3LC", True),  # flags URXBP3
        ("LBDPFHSL", True),  # flags LBXPFHS (single-L suffix)
        ("LBDTSTLC", True),  # flags LBXTST
        ("SDNPFOAL", True),  # flags SSNPFOA
        ("LBDT4FSI", False),  # SI-unit conversion, not a flag
        ("URDXYZLC", False),  # no measurement partner in the file
    ],
)
def test_lod_flag_detection(col: str, expected: bool) -> None:
    cols = ["SEQN", "URXBP3", "LBXPFHS", "LBXTST", "SSNPFOA", "LBXT4F", col]
    assert contracts._is_lod_flag(col, cols) is expected


def nhanes_frame(**overrides: object) -> pd.DataFrame:
    base = {
        "SEQN": [1, 2, 3],
        "WTSB2YR": [10.0, 0.0, np.nan],
        "URXBP3": [1.0, 0.28, 5.0],
        "URDBP3LC": [0.0, 1.0, 0.0],
    }
    base.update(overrides)  # type: ignore[arg-type]
    return pd.DataFrame(base)


def test_valid_nhanes_frame_passes() -> None:
    contracts.validate_nhanes("EPHPP_H", nhanes_frame())


@pytest.mark.parametrize(
    "overrides",
    [
        {"SEQN": [1, 1, 3]},  # duplicate participant
        {"WTSB2YR": [10.0, -1.0, 2.0]},  # negative sample weight
        {"URDBP3LC": [0.0, 2.0, 0.0]},  # comment code outside 0/1
    ],
)
def test_broken_nhanes_frames_fail(overrides: dict[str, object]) -> None:
    with pytest.raises(pandera.errors.SchemaErrors):
        contracts.validate_nhanes("EPHPP_H", nhanes_frame(**overrides))


def test_prescription_file_allows_repeated_participants() -> None:
    df = pd.DataFrame({"SEQN": [1, 1, 2], "RXDDRUG": ["A", "B", "C"]})
    contracts.validate_nhanes("RXQ_RX_H", df)


def test_open_facts_requires_barcode() -> None:
    df = pd.DataFrame(
        {
            "code": [None],
            "product_name": ["x"],
            "brands": [None],
            "categories_tags": [None],
            "countries_en": [None],
            "ingredients_text": [None],
            "last_modified_t": ["1700000000"],
        }
    )
    with pytest.raises(pandera.errors.SchemaErrors):
        contracts.OpenFactsProducts.validate(df, lazy=True)


def test_cscp_rejects_unparseable_dates() -> None:
    df = pd.DataFrame(
        {
            "CDPHId": ["1"],
            "ProductName": ["p"],
            "CasNumber": ["131-57-7"],
            "ChemicalName": ["Benzophenone-3"],
            "InitialDateReported": ["2019-01-01"],
            "MostRecentDateReported": ["01/02/2019"],
        }
    )
    with pytest.raises(pandera.errors.SchemaErrors):
        contracts.CscpReports.validate(df, lazy=True)
