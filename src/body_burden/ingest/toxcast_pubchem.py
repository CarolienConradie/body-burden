"""ToxCast invitrodb v4.3 per-sample activity, from the release's PubChem-deposition export
(`pubchem_invitrodb_v4_3_*.zip`, CC0, 193 MB): one workbook per assay endpoint (aeid).

Each Results row is one tested sample: its DTXSID (inside the dashboard URL), the
continuous hit call (hitc, -1..1; active at >= 0.9 by ToxCast's research convention),
AC50 and BMD in micromolar. The first six rows describe the columns and are skipped.

This export has no mc6 cautionary flags; those live only in the 7.5 GB summary zip.
"""

from __future__ import annotations

import io
import re
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

AEID = re.compile(r"aeid(\d+)_for_pubchem")
DTXSID = re.compile(r"(DTXSID\d+)")
HEADER_ROWS = 6  # PUBCHEM_RESULT_TAG, RESULT_TYPE, RESULT_DESCR, RESULT_UNIT, two attribute rows
COLUMNS = ["aeid", "spid", "dtxsid", "pubchem_outcome", "ac50_um", "hitc", "bmd_um"]


def parse_workbook(name: str, data: bytes) -> pd.DataFrame:
    m = AEID.search(name)
    if not m:
        raise ValueError(f"{name}: no aeid in file name")
    raw = pd.read_excel(io.BytesIO(data), sheet_name="Results", header=None, dtype=str)
    header = raw.iloc[0].tolist()
    expected = {
        "PUBCHEM_EXT_DATASOURCE_REGID",
        "PUBCHEM_ACTIVITY_OUTCOME",
        "PUBCHEM_ACTIVITY_URL",
        "AC50",
        "HITC",
        "BMD",
    }
    if not expected <= set(header):
        raise ValueError(f"{name}: Results sheet columns changed: {header}")
    body = raw.iloc[HEADER_ROWS:].set_axis(header, axis=1)
    return pd.DataFrame(
        {
            "aeid": int(m.group(1)),
            "spid": body["PUBCHEM_EXT_DATASOURCE_REGID"].to_numpy(),
            "dtxsid": body["PUBCHEM_ACTIVITY_URL"].str.extract(DTXSID, expand=False).to_numpy(),
            "pubchem_outcome": pd.to_numeric(body["PUBCHEM_ACTIVITY_OUTCOME"])
            .astype(float)
            .to_numpy(),
            "ac50_um": pd.to_numeric(body["AC50"]).astype(float).to_numpy(),
            "hitc": pd.to_numeric(body["HITC"]).astype(float).to_numpy(),
            "bmd_um": pd.to_numeric(body["BMD"]).astype(float).to_numpy(),
        },
        columns=COLUMNS,
    )


def _parse_member(args: tuple[str, str]) -> pd.DataFrame:
    zip_path, name = args
    with zipfile.ZipFile(zip_path) as z:
        return parse_workbook(name, z.read(name))


def read_export(zip_path: Path, workers: int = 8) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if n.endswith(".xlsx")]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        parts = list(pool.map(_parse_member, [(str(zip_path), n) for n in names], chunksize=8))
    return pd.concat(parts, ignore_index=True)
