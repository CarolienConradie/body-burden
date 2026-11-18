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


def _dump_lines(n_good: int, broken: int, blank: int) -> list[str]:
    """A dump shaped like the 2026-11 Open Beauty Facts export.

    `blank` empty lines straight after the header, and `broken` products whose
    ingredients text holds a raw newline — in an unquoted TSV that splits one
    product across two lines, neither with the header's field count.
    """
    cols = [*open_facts.KEEP_COLUMNS, "extra_column"]
    good = [
        "\t".join({"code": str(i), "product_name": f"P{i}"}.get(c, "") for c in cols)
        for i in range(n_good)
    ]
    split = []
    for i in range(broken):
        row = {"code": f"b{i}", "product_name": "Broken", "ingredients_text": "aqua,\nparfum"}
        split.append("\t".join(row.get(c, "") for c in cols))
    return ["\t".join(cols), *[""] * blank, *good, *split]


def _write_lines(path: Path, lines: list[str]) -> Path:
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def test_open_facts_drops_split_rows_and_blank_lines_and_counts_them(tmp_path: Path) -> None:
    # The 2026-11 dump has blank lines after the header and a few products split by
    # a raw newline. DuckDB's strict sniffer refused the whole file, which failed the
    # weekly refresh from 2026-11-09. A handful of bad lines must not sink 80,000
    # good ones — but every dropped line is counted, never silently lost.
    path = _write_lines(tmp_path / "d.csv.gz", _dump_lines(n_good=5000, broken=2, blank=3))
    df = open_facts.read_dump(path)
    assert len(df) == 5000
    assert set(df["product_name"]) == {f"P{i}" for i in range(5000)}
    # Each split product leaves two malformed lines behind.
    assert df.attrs["rejected_lines"] == 4


def test_open_facts_fails_when_too_much_of_the_dump_is_malformed(tmp_path: Path) -> None:
    # Above REJECT_LIMIT the file is broken, not merely untidy — stop the refresh.
    path = _write_lines(tmp_path / "d.csv.gz", _dump_lines(n_good=100, broken=5, blank=0))
    with pytest.raises(ValueError, match="malformed"):
        open_facts.read_dump(path)


def test_open_facts_reads_brands_en_when_brands_is_gone(tmp_path: Path) -> None:
    # The 2026-11 export dropped the free-text `brands` column; `brands_en` holds tag
    # slugs instead, with the literal string "null" where there is none.
    cols = [c if c != "brands" else "brands_en" for c in open_facts.KEEP_COLUMNS]
    rows = [{"code": "1", "brands_en": "aroma-zone"}, {"code": "2", "brands_en": "null"}]
    lines = ["\t".join(cols)] + ["\t".join(r.get(c, "") for c in cols) for r in rows]
    df = open_facts.read_dump(_write_lines(tmp_path / "d.csv.gz", lines))
    assert df.loc[0, "brands"] == "aroma-zone"
    assert pd.isna(df.loc[1, "brands"])
    assert "brands_en" not in df.columns


def test_open_facts_timestamps_come_from_whichever_column_holds_epoch_seconds(
    tmp_path: Path,
) -> None:
    # The 2026-11 export swapped `*_t` and `*_datetime`: `created_t` holds ISO text
    # and `created_datetime` the Unix seconds the warehouse wants. A row with only
    # ISO text left is converted rather than dropped.
    cols = [*open_facts.KEEP_COLUMNS, "created_datetime", "last_modified_datetime"]
    rows = [
        {  # swapped, as in the 2026-11 dump
            "code": "1",
            "created_t": "2025-07-04T06:14:42Z",
            "created_datetime": "1751609682",
            "last_modified_t": "2025-07-04T06:14:46Z",
            "last_modified_datetime": "1751609686",
        },
        {  # the old layout
            "code": "2",
            "created_t": "1751609682",
            "created_datetime": "2025-07-04T06:14:42Z",
            "last_modified_t": "1751609686",
            "last_modified_datetime": "",
        },
        {"code": "3", "created_t": "2025-07-04T06:14:42Z", "last_modified_t": ""},  # ISO only
    ]
    lines = ["\t".join(cols)] + ["\t".join(r.get(c, "") for c in cols) for r in rows]
    df = open_facts.read_dump(_write_lines(tmp_path / "d.csv.gz", lines))
    assert list(df["created_t"]) == ["1751609682", "1751609682", "1751609682"]
    assert df.loc[0, "last_modified_t"] == "1751609686"
    assert df.loc[1, "last_modified_t"] == "1751609686"
    assert pd.isna(df.loc[2, "last_modified_t"])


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
