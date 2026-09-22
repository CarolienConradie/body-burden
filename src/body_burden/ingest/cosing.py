"""EU CosIng via the search API behind the official CosIng site.

The API serves at most 10,000 hits per query (page 51 of 200 comes back empty), so a
plain page-through would silently drop most of the 33k ingredients.

Range filters on `substanceId` proved unreliable (unrelated ranges returned identical
counts), but exact `terms` filters behave. So the records are split into disjoint
buckets by ingredient function: "has function f" vs "doesn't have f", recursing on the
next function until every bucket is under the cap. The buckets are disjoint, so
they must add up exactly to the unfiltered total, and the final table must have one
row per search document (`reference`). Either check failing stops the load.

The index itself holds some exact duplicate documents (same substanceId and content,
different document reference; 16 of 33,654 ingredients on 2026-09-21). Raw keeps every
document. Staging collapses them to one row per substanceId and counts what it merged.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pandas as pd

from body_burden.http import PoliteClient

PAGE_SIZE = 200  # the API's maximum; larger requests are truncated to 200
RESULT_CAP = 10_000

FIELDS = [
    "substanceId",
    "itemType",
    "inciName",
    "inciUsaName",
    "innName",
    "phEurName",
    "chemicalName",
    "chemicalDescription",
    "casNo",
    "ecNo",
    "functionName",
    "status",
    "annexNo",
    "refNo",
    "cosmeticRestriction",
    "maximumConcentration",
    "wordingOfConditions",
    "otherRestrictions",
    "sccsOpinion",
    "identifiedIngredient",
    "perfuming",
    "currentVersion",
    "url",
]


class CosingCoverageError(RuntimeError):
    """The slices did not add up to the total: some records would be silently missed."""


@dataclass(frozen=True)
class Bucket:
    has: tuple[str, ...] = ()
    lacks: tuple[str, ...] = ()

    def split(self, function: str) -> tuple[Bucket, Bucket]:
        return Bucket((*self.has, function), self.lacks), Bucket(self.has, (*self.lacks, function))


ALL = Bucket()


@dataclass(frozen=True)
class CosingApi:
    url: str
    api_key: str
    client: PoliteClient

    def search(self, item_type: str, bucket: Bucket, page: int, page_size: int) -> dict[str, Any]:
        must: list[dict[str, Any]] = [{"terms": {"itemType": [item_type]}}]
        must += [{"terms": {"functionName": [f]}} for f in bucket.has]
        must_not = [{"terms": {"functionName": [f]}} for f in bucket.lacks]
        query = json.dumps({"bool": {"must": must, "must_not": must_not}})
        response = self.client.post(
            self.url,
            params={"apiKey": self.api_key, "text": "*", "pageSize": page_size, "pageNumber": page},
            files={"query": (None, query, "application/json")},
        )
        payload: dict[str, Any] = response.json()
        return payload

    def total(self, item_type: str, bucket: Bucket = ALL) -> int:
        return int(self.search(item_type, bucket, 1, 1)["totalResults"])

    def function_names(self) -> list[str]:
        payload = self.search("function", ALL, 1, PAGE_SIZE)
        names = {
            n
            for hit in payload.get("results", [])
            for n in hit.get("metadata", {}).get("functionName", [])
        }
        if len(names) != int(payload["totalResults"]):
            raise CosingCoverageError("function list is incomplete")
        return sorted(names)


def plan_buckets(
    api: CosingApi, item_type: str, functions: list[str], bucket: Bucket = ALL
) -> list[tuple[Bucket, int]]:
    """Split on each function in turn until every bucket holds at most RESULT_CAP records."""
    n = api.total(item_type, bucket)
    if n == 0:
        return []
    if n <= RESULT_CAP:
        return [(bucket, n)]
    used = set(bucket.has) | set(bucket.lacks)
    remaining = [f for f in functions if f not in used]
    if not remaining:
        raise CosingCoverageError(f"{n} records in {bucket} and no function left to split on")
    with_f, without_f = bucket.split(remaining[0])
    return plan_buckets(api, item_type, functions, with_f) + plan_buckets(
        api, item_type, functions, without_f
    )


def fetch_item_type(api: CosingApi, item_type: str) -> pd.DataFrame:
    expected = api.total(item_type)
    buckets = plan_buckets(api, item_type, api.function_names())
    planned = sum(n for _, n in buckets)
    if planned != expected:
        raise CosingCoverageError(f"{item_type}: buckets cover {planned} of {expected} records")
    rows: list[dict[str, Any]] = []
    for bucket, n in buckets:
        for page in range(1, -(-n // PAGE_SIZE) + 1):
            for hit in api.search(item_type, bucket, page, PAGE_SIZE).get("results", []):
                meta = hit.get("metadata", {})
                rows.append(
                    {"reference": hit.get("reference")} | {f: _flatten(meta.get(f)) for f in FIELDS}
                )
    df = pd.DataFrame(rows, columns=["reference", *FIELDS])
    # Paging without a stable sort could repeat or skip documents; either shows up here.
    if len(df) != expected or df["reference"].nunique() != expected:
        raise CosingCoverageError(
            f"{item_type}: fetched {len(df)} rows ({df['reference'].nunique()} unique "
            f"documents), API reports {expected}"
        )
    return df


def _flatten(value: Any) -> str | None:
    """The API wraps every field in a list. Single values become text and multi-valued
    fields (functions, CAS lists) are joined with ' | ' so nothing is dropped."""
    if value is None:
        return None
    if isinstance(value, list):
        parts = [str(v).strip() for v in value if v not in (None, "")]
        return " | ".join(parts) if parts else None
    return str(value)
