"""Data contracts for the raw layer (pandera).

These run inside each Dagster asset before anything is written. A contract failure
stops the load, because an upstream schema change should fail loudly, not flow
silently into the marts. Semantic checks (value ranges, cross-table consistency) live
in dbt tests on staging.
"""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa
from pandera.typing import Series

CAS_PATTERN = r"^\d{2,7}-\d{2}-\d$"
LOD_FLAG_VALUES = [0.0, 1.0]


class OpenFactsProducts(pa.DataFrameModel):
    code: Series[str] = pa.Field(nullable=False, str_length={"min_value": 1})
    product_name: Series[str] = pa.Field(nullable=True)
    brands: Series[str] = pa.Field(nullable=True)
    categories_tags: Series[str] = pa.Field(nullable=True)
    countries_en: Series[str] = pa.Field(nullable=True)
    ingredients_text: Series[str] = pa.Field(nullable=True)
    last_modified_t: Series[str] = pa.Field(nullable=True, str_matches=r"^\d+$")

    class Config:
        strict = False
        coerce = False


class CscpReports(pa.DataFrameModel):
    CDPHId: Series[str] = pa.Field(nullable=False, str_matches=r"^\d+$")
    ProductName: Series[str] = pa.Field(nullable=True)
    CasNumber: Series[str] = pa.Field(nullable=True)
    ChemicalName: Series[str] = pa.Field(nullable=False)
    InitialDateReported: Series[str] = pa.Field(
        nullable=True, str_matches=r"^\d{1,2}/\d{1,2}/\d{4}$"
    )
    MostRecentDateReported: Series[str] = pa.Field(
        nullable=True, str_matches=r"^\d{1,2}/\d{1,2}/\d{4}$"
    )

    class Config:
        strict = False


class CosingRecords(pa.DataFrameModel):
    reference: Series[str] = pa.Field(nullable=False, unique=True)
    # Not unique in raw: the index holds duplicate documents; staging dedupes.
    substanceId: Series[str] = pa.Field(nullable=False, str_matches=r"^\d+$")
    itemType: Series[str] = pa.Field(isin=["ingredient", "substance"])
    inciName: Series[str] = pa.Field(nullable=True)
    casNo: Series[str] = pa.Field(nullable=True)
    functionName: Series[str] = pa.Field(nullable=True)

    class Config:
        strict = False


class ToxcastSampleHits(pa.DataFrameModel):
    aeid: Series[int] = pa.Field(gt=0)
    spid: Series[str] = pa.Field(nullable=False)
    dtxsid: Series[str] = pa.Field(nullable=True, str_matches=r"^DTXSID\d+$")
    pubchem_outcome: Series[float] = pa.Field(isin=[1.0, 2.0, 3.0], nullable=True)
    ac50_um: Series[float] = pa.Field(gt=0, nullable=True)
    hitc: Series[float] = pa.Field(ge=-1, le=1, nullable=True)
    bmd_um: Series[float] = pa.Field(gt=0, nullable=True)

    class Config:
        strict = True


def nhanes_schema(file: str, columns: list[str]) -> pa.DataFrameSchema:
    """Built per file: SEQN unique and positive; comment codes (…LC / …L fields next to a
    measurement) only 0/1; sample weights non-negative."""
    checks: dict[str, pa.Column] = {
        "SEQN": pa.Column(int, pa.Check.gt(0), unique=_seqn_unique(file), nullable=False),
    }
    for col in columns:
        if col.startswith(("WT", "WTSSB")):
            checks[col] = pa.Column(float, pa.Check.ge(0), nullable=True)
        elif _is_lod_flag(col, columns):
            checks[col] = pa.Column(float, pa.Check.isin(LOD_FLAG_VALUES), nullable=True)
    return pa.DataFrameSchema(checks, strict=False, name=file)


def _seqn_unique(file: str) -> bool:
    # The prescription file has one row per participant per medicine.
    return not file.startswith("RXQ_RX")


def _is_lod_flag(col: str, columns: list[str]) -> bool:
    """URDBP3LC flags URXBP3, LBDPFHSL flags LBXPFHS, SDNPFOAL flags SSNPFOA. Only treat a
    column as a flag when its measurement partner exists, so e.g. a label ending in L
    that isn't a comment code is left alone."""
    for flag_prefix, value_prefix, suffix in (
        ("URD", "URX", "LC"),
        ("LBD", "LBX", "LC"),
        ("LBD", "LBX", "L"),
        ("SD", "SS", "L"),
    ):
        if col.startswith(flag_prefix) and col.endswith(suffix):
            core = col[len(flag_prefix) : -len(suffix)]
            if any(
                c.startswith(value_prefix) and core and c[len(value_prefix) :].startswith(core)
                for c in columns
            ):
                return True
    return False


def validate_nhanes(file: str, df: pd.DataFrame) -> pd.DataFrame:
    validated: pd.DataFrame = nhanes_schema(file, list(df.columns)).validate(df, lazy=True)
    return validated
