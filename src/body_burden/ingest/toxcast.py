"""ToxCast invitrodb summary files (CC0) from EPA's Clowder repository.

Only the small annotation, target-mapping and cytotoxicity workbooks are pulled. The
7.5 GB summary zip is replaced by per-chemical CTX API calls once chemicals are
resolved (Phase 4).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from body_burden.http import PoliteClient


@dataclass(frozen=True)
class ClowderFile:
    file_id: str
    filename: str
    size: int


def list_files(api: str, dataset_id: str, client: PoliteClient) -> list[ClowderFile]:
    listing: list[dict[str, Any]] = client.get(f"{api}/datasets/{dataset_id}/files").json()
    return [ClowderFile(f["id"], f["filename"], int(f.get("size") or 0)) for f in listing]


def pick(files: list[ClowderFile], prefix: str) -> ClowderFile:
    matches = [f for f in files if f.filename.startswith(prefix) and f.filename.endswith(".xlsx")]
    if len(matches) != 1:
        names = [f.filename for f in files]
        raise ValueError(f"expected exactly one {prefix}*.xlsx in the release, found {names}")
    return matches[0]


def download(api: str, f: ClowderFile, landing: Path, client: PoliteClient) -> Path:
    dest = client.download(f"{api}/files/{f.file_id}/blob", landing / f.filename)
    if f.size and dest.stat().st_size != f.size:
        raise ValueError(f"{f.filename}: got {dest.stat().st_size} bytes, listing says {f.size}")
    return dest


def read_workbook(path: Path) -> dict[str, pd.DataFrame]:
    """Every sheet, all columns as text. Staging does the typing."""
    sheets = pd.read_excel(path, sheet_name=None, dtype=str, engine="openpyxl")
    return {name: df for name, df in sheets.items() if not df.empty}
