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


# Share of data lines that may be malformed before the dump counts as broken. The
# 2026-11 export has 5 products split by a raw newline in a free-text field — an
# unquoted TSV has no way to escape one — out of ~80,700: about 0.01%.
REJECT_LIMIT = 0.001

_READ = (
    "read_csv(?, delim='\t', quote='', escape='', header=true, all_varchar=true, "
    "compression='gzip', sample_size=-1, ignore_errors=true, store_rejects=true, "
    "rejects_table='dump_rejects')"
)


def read_dump(path: Path) -> pd.DataFrame:
    """Keep only the columns the warehouse uses, all as text; typing happens in dbt staging.

    Lines without the header's field count are skipped, counted and reported in
    `df.attrs["rejected_lines"]` — never silently lost. Strict parsing refused the
    whole file over a handful of them (the weekly refresh failed from 2026-11-09);
    more than REJECT_LIMIT of the file still fails, because then the dump is broken.
    """
    con = duckdb.connect()
    try:
        header = con.execute(f"select * from {_READ} limit 0", [str(path)]).fetchdf()
        sources = {c: _source_column(c, list(header.columns)) for c in KEEP_COLUMNS}
        missing = [c for c, src in sources.items() if src is None]
        if missing:
            raise ValueError(f"{path.name}: dump is missing expected columns {missing}")
        available = list(header.columns)
        cols = ", ".join(
            f'{_epoch_seconds(c, available)} as "{c}"'
            if c in EPOCH_COLUMNS
            else f'"{src}" as "{c}"'
            for c, src in sources.items()
        )
        df = con.execute(f"select {cols} from {_READ}", [str(path)]).fetchdf()
        rejected = con.execute("select count(distinct line) from dump_rejects").fetchone()
    finally:
        con.close()
    rejected_lines = int(rejected[0]) if rejected else 0
    total = len(df) + rejected_lines
    if total and rejected_lines / total > REJECT_LIMIT:
        raise ValueError(
            f"{path.name}: {rejected_lines} of {total} lines are malformed "
            f"(limit {REJECT_LIMIT:.1%}) — the dump looks broken, not untidy"
        )
    if sources["brands"] != "brands":
        # brands_en writes "null" where a product has no brand.
        df["brands"] = df["brands"].mask(df["brands"].str.lower().eq("null"))
    df.attrs["rejected_lines"] = rejected_lines
    df.attrs["column_sources"] = {c: s for c, s in sources.items() if s != c}
    return df


# Columns the export has renamed. The 2026-11 dumps of both catalogues dropped the
# free-text `brands` column; `brands_en` carries the brand as a tag slug
# ("aroma-zone"), which is the closest thing left. Used only when the original is gone.
FALLBACKS = {"brands": "brands_en"}


# Unix-seconds columns. The 2026-11 export swapped each with its `*_datetime` sibling
# (`created_t` holds "2025-07-04T06:14:42Z", `created_datetime` holds 1751609682), so
# the label is not trusted: take digits from whichever of the pair has them, and
# fall back to converting an ISO timestamp. Staging still sees epoch seconds as text.
EPOCH_COLUMNS = ("created_t", "last_modified_t")


def _epoch_seconds(name: str, available: list[str]) -> str:
    pair = [c for c in (name, name.removesuffix("_t") + "_datetime") if c in available]
    digits = [f"""case when regexp_full_match("{c}", '[0-9]+') then "{c}" end""" for c in pair]
    iso = [
        f"""cast(cast(epoch(try_cast("{c}" as timestamptz)) as bigint) as varchar)""" for c in pair
    ]
    return f"coalesce({', '.join(digits + iso)})"


def _source_column(name: str, available: list[str]) -> str | None:
    if name in available:
        return name
    fallback = FALLBACKS.get(name)
    return fallback if fallback in available else None
