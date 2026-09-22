"""Project paths and the verified source config (config/sources.yaml)."""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("BODY_BURDEN_DATA", ROOT / "data"))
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
