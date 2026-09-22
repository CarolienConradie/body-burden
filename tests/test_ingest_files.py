"""File-format handling: Open*Facts TSV quirks, SAS zeros, raw layout."""

from __future__ import annotations

import gzip
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from body_burden import storage
from body_burden.ingest import nhanes, open_facts


def write_dump(path: Path, rows: list[dict[str, str]]) -> Path:
    cols = [*open_facts.KEEP_COLUMNS, "extra_column"]
    lines = ["\t".join(cols)] + ["\t".join(r.get(c, "") for c in cols) for r in rows]
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def test_open_facts_keeps_literal_quotes(tmp_path: Path) -> None:
    # A stray quote must not swallow the following rows (the dump is unquoted TSV).
    path = write_dump(
        tmp_path / "d.csv.gz",
        [
            {"code": "1", "product_name": 'Crème "extra', "ingredients_text": "aqua, parfum"},
            {"code": "2", "product_name": "Soap", "ingredients_text": ""},
        ],
    )
    df = open_facts.read_dump(path)
    assert list(df["code"]) == ["1", "2"]
    assert df.loc[0, "product_name"] == 'Crème "extra'
    assert "extra_column" not in df.columns


def test_open_facts_missing_column_fails(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv.gz"
    with gzip.open(path, "wt") as f:
        f.write("code\tproduct_name\n1\tx\n")
    with pytest.raises(ValueError, match="missing expected columns"):
        open_facts.read_dump(path)


def test_sas_denormal_zeros_become_zero_but_missing_stays_missing() -> None:
    df = pd.DataFrame({"SEQN": [1, 2, 3], "URXUCR": [5.397605346934028e-79, np.nan, 88.0]})
    out = nhanes.clean_sas_zeros(df)
    assert out.loc[0, "URXUCR"] == 0.0
    assert np.isnan(out.loc[1, "URXUCR"])
    assert out.loc[2, "URXUCR"] == 88.0


@pytest.mark.parametrize(
    ("file", "expected"), [("PHTHTE_H", "PHTHTE"), ("ALB_CR_I", "ALB_CR"), ("RXQ_RX_G", "RXQ_RX")]
)
def test_stem(file: str, expected: str) -> None:
    assert nhanes.stem(file) == expected


def test_raw_layout_and_checksum(tmp_path: Path) -> None:
    path = storage.raw_path("cosing", "ingredient", {"snapshot_date": "2026-09-21"})
    assert path.parts[-3:] == ("cosing", "snapshot_date=2026-09-21", "ingredient.parquet")
    result = storage.write_parquet(pd.DataFrame({"a": [1, 2]}), path)
    assert result.rows == 2 and len(result.sha256) == 64
    assert not path.with_suffix(".parquet.part").exists()
