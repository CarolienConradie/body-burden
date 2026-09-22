"""Open Beauty Facts / Open Products Facts: daily full-dump snapshots.

The dumps are tab-separated with no quoting (a stray quote inside a product name is
literal text), so we read them with DuckDB and quote='' rather than the csv module.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from body_burden.http import PoliteClient

KEEP_COLUMNS = [
    "code",
    "product_name",
    "generic_name",
    "brands",
    "categories_tags",
    "countries_en",
    "ingredients_text",
    "ingredients_tags",
    "created_t",
    "last_modified_t",
]


def download_dump(url: str, landing: Path, client: PoliteClient) -> Path:
    return client.download(url, landing / Path(url).name)


def read_dump(path: Path) -> pd.DataFrame:
    """Keep only the columns the warehouse uses, all as text; typing happens in dbt staging."""
    con = duckdb.connect()
    header = con.execute(
        "select * from read_csv(?, delim='\t', quote='', escape='', header=true, "
        "all_varchar=true, compression='gzip', sample_size=-1) limit 0",
        [str(path)],
    ).fetchdf()
    missing = [c for c in KEEP_COLUMNS if c not in header.columns]
    if missing:
        raise ValueError(f"{path.name}: dump is missing expected columns {missing}")
    cols = ", ".join(f'"{c}"' for c in KEEP_COLUMNS)
    df = con.execute(
        f"select {cols} from read_csv(?, delim='\t', quote='', escape='', header=true, "
        "all_varchar=true, compression='gzip', sample_size=-1, ignore_errors=false)",
        [str(path)],
    ).fetchdf()
    con.close()
    return df
