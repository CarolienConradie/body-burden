"""NHANES SAS transport (.xpt) files, one parquet per file per cycle."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from body_burden.http import PoliteClient

BASE = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/{year}/DataFiles/{file}.xpt"


def file_url(year: str, file: str) -> str:
    return BASE.format(year=year, file=file)


def download_xpt(year: str, file: str, landing: Path, client: PoliteClient) -> Path:
    return client.download(file_url(year, file), landing / f"{file}.xpt")


def read_xpt(path: Path) -> pd.DataFrame:
    df = pd.read_sas(path, format="xport", encoding="latin-1")
    # SAS stores every number as float. SEQN is an integer id, so cast it and fail on anything odd.
    if "SEQN" not in df.columns:
        raise ValueError(f"{path.name}: no SEQN column")
    if (df["SEQN"] % 1 != 0).any():
        raise ValueError(f"{path.name}: non-integer SEQN values")
    df["SEQN"] = df["SEQN"].astype("int64")
    return clean_sas_zeros(df)


def clean_sas_zeros(df: pd.DataFrame) -> pd.DataFrame:
    """pandas reads an exact SAS zero in some NHANES xport files as a tiny denormal
    (about 5.4e-79). Map those back to 0.0; real NaN (SAS missing) is left alone."""
    num = df.select_dtypes("number").columns.drop("SEQN", errors="ignore")
    out = df.copy()
    out[num] = out[num].mask(out[num].abs() < 1e-70, 0.0)
    return out


def stem(file: str) -> str:
    """'PHTHTE_H' -> 'PHTHTE', 'ALB_CR_I' -> 'ALB_CR'."""
    return file.rsplit("_", 1)[0]
