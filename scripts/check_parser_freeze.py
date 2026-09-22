"""Check that the current parser still reproduces the population the gold set was
sampled from (deviations log: C1, deviation 4). Exits non-zero on any difference.

    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/check_parser_freeze.py
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import duckdb
import pandas as pd

from body_burden.resolution.parse import normalise, split_ingredients

ROOT = Path(__file__).resolve().parents[1]
FROZEN_OUTPUT_SHA256 = "b30ad4475146f79e6cb2613d768eb03a3c7d2fc80d62b31b74487e0170e07c35"
COLUMNS = ["product_id", "position", "raw_text", "normalised_text", "may_contain"]


def output_hash(df: pd.DataFrame) -> str:
    ordered = df[COLUMNS].sort_values(["product_id", "position"]).reset_index(drop=True)
    return hashlib.sha256(
        pd.util.hash_pandas_object(ordered, index=False).values.tobytes()
    ).hexdigest()


def main() -> None:
    with duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True) as con:
        products = con.execute(
            "select product_id, ingredients_text from staging.stg_products "
            "where ingredients_text is not null"
        ).fetchall()
    rows = [
        (pid, m.position, m.raw_text, key, m.may_contain)
        for pid, text in products
        for m in split_ingredients(text)
        if (key := normalise(m.raw_text))
    ]
    got = output_hash(pd.DataFrame(rows, columns=COLUMNS))
    print(f"{len(rows)} mentions, output hash {got}")
    if got != FROZEN_OUTPUT_SHA256:
        sys.exit("parser output differs from the frozen population: resampling rules apply")


if __name__ == "__main__":
    main()
