"""CosIng loader: coverage guarantees under the API's 10,000-hit cap."""

from __future__ import annotations

from typing import Any

import pytest

from body_burden.ingest import cosing
from body_burden.ingest.cosing import ALL, Bucket, CosingApi, CosingCoverageError


def record(sid: str, *functions: str, ref: str | None = None) -> dict[str, Any]:
    return {
        "reference": ref or f"doc-{sid}",
        "metadata": {
            "substanceId": [sid],
            "itemType": ["ingredient"],
            "inciName": [f"X{sid}"],
            "functionName": list(functions),
        },
    }


class FakeApi(CosingApi):
    """In-memory stand-in that applies the same bucket semantics as the real API."""

    def __init__(
        self, records: list[dict[str, Any]], functions: list[str], shuffle_pages: bool = False
    ) -> None:
        object.__setattr__(self, "records", records)
        object.__setattr__(self, "functions", functions)
        object.__setattr__(self, "shuffle_pages", shuffle_pages)
        object.__setattr__(self, "calls", 0)

    def search(self, item_type: str, bucket: Bucket, page: int, page_size: int) -> dict[str, Any]:
        object.__setattr__(self, "calls", self.calls + 1)
        if item_type == "function":
            hits = [{"metadata": {"functionName": [f]}} for f in self.functions]
            return {"totalResults": len(hits), "results": hits}
        hits = [
            r
            for r in self.records
            if all(f in r["metadata"]["functionName"] for f in bucket.has)
            and not any(f in r["metadata"]["functionName"] for f in bucket.lacks)
        ]
        start = (page - 1) * page_size
        window = hits[start : start + page_size]
        if self.shuffle_pages and page > 1:  # unstable paging: repeat the first page
            window = hits[:page_size]
        return {"totalResults": len(hits), "results": window}


@pytest.fixture
def small_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cosing, "RESULT_CAP", 3)
    monkeypatch.setattr(cosing, "PAGE_SIZE", 2)


def test_buckets_are_disjoint_and_cover_everything(small_cap: None) -> None:
    recs = [
        record("1", "A"),
        record("2", "A"),
        record("3", "A", "B"),
        record("4", "A", "B"),
        record("5", "A", "C"),
        record("6", "A", "C"),
        record("99"),
    ]  # 99: no function
    api = FakeApi(recs, ["A", "B", "C"])
    buckets = cosing.plan_buckets(api, "ingredient", ["A", "B", "C"])
    assert all(n <= 3 for _, n in buckets)
    assert sum(n for _, n in buckets) == len(recs)
    df = cosing.fetch_item_type(api, "ingredient")
    assert sorted(df["substanceId"]) == sorted(r["metadata"]["substanceId"][0] for r in recs)


def test_unsplittable_bucket_fails_loudly(small_cap: None) -> None:
    api = FakeApi([record(str(i), "A") for i in range(5)], ["A"])
    with pytest.raises(CosingCoverageError, match="no function left"):
        cosing.plan_buckets(api, "ingredient", ["A"])


def test_unstable_paging_is_detected(small_cap: None) -> None:
    api = FakeApi([record(str(i)) for i in range(3)], [], shuffle_pages=True)
    with pytest.raises(CosingCoverageError, match="unique documents"):
        cosing.fetch_item_type(api, "ingredient")


def test_duplicate_index_documents_are_kept_in_raw(small_cap: None) -> None:
    recs = [record("1", ref="a"), record("1", ref="b"), record("2")]
    df = cosing.fetch_item_type(FakeApi(recs, []), "ingredient")
    assert len(df) == 3 and df["substanceId"].nunique() == 2


def test_flatten_joins_multi_valued_fields() -> None:
    assert cosing._flatten(["UV FILTER", "", None, "UV ABSORBER"]) == "UV FILTER | UV ABSORBER"
    assert cosing._flatten([]) is None
    assert cosing._flatten(None) is None
    assert Bucket() == ALL
