"""Raw-layer layout and parquet writing.

Raw data lives under data/raw/<source>/<partition key>=<value>/<table>.parquet
(Hive-style), so DuckDB and dbt can read every snapshot with one glob.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from body_burden.settings import RAW_DIR


@dataclass(frozen=True)
class WriteResult:
    path: Path
    rows: int
    sha256: str


def raw_path(source: str, table: str, partition: dict[str, str] | None = None) -> Path:
    path = RAW_DIR / source
    for key, value in (partition or {}).items():
        path = path / f"{key}={value}"
    return path / f"{table}.parquet"


def write_parquet(df: pd.DataFrame, path: Path) -> WriteResult:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.part")
    df.to_parquet(tmp, index=False)
    tmp.replace(path)
    return WriteResult(path=path, rows=len(df), sha256=sha256_file(path))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()
