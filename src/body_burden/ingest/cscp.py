"""California Safe Cosmetics Program: one static CSV (last modified 2023)."""

from __future__ import annotations

import io

import pandas as pd

from body_burden.http import PoliteClient


def fetch_cscp(url: str, client: PoliteClient) -> pd.DataFrame:
    body = client.get(url).content
    # Everything as text in raw; staging casts ids and parses the M/D/YYYY dates.
    return pd.read_csv(io.BytesIO(body), dtype=str, keep_default_na=False, na_values=[""])
