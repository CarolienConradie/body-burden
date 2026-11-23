"""Project paths and the verified source config (config/sources.yaml)."""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]


def _data_dir() -> Path:
    """BODY_BURDEN_DATA, which must be absolute: dbt bakes the path into every view it builds,
    so a relative one would work from one directory and silently point nowhere from another."""
    value = os.environ.get("BODY_BURDEN_DATA") or None
    if value is None:
        return ROOT / "data"
    path = Path(value)
    if not path.is_absolute():
        raise ValueError(
            f"BODY_BURDEN_DATA must be an absolute path, got {value!r}; "
            'use e.g. BODY_BURDEN_DATA="$PWD/data" (dbt views embed this path)'
        )
    return path


DATA_DIR = _data_dir()
RAW_DIR = DATA_DIR / "raw"
LANDING_DIR = DATA_DIR / "landing"  # downloaded files before conversion; safe to delete
WAREHOUSE = DATA_DIR / "warehouse.duckdb"
DBT_DIR = ROOT / "dbt"
USER_AGENT = "body-burden/0.1 (open research project; non-commercial)"


@cache
def sources() -> dict[str, Any]:
    with (ROOT / "config" / "sources.yaml").open() as f:
        loaded: dict[str, Any] = yaml.safe_load(f)
    return loaded
