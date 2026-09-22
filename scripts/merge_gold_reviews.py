"""Merge the owner's review decisions from the review page into a gold labels file.

The review page stores one document per reviewed row in its `reviews` collection. Claude
exports that collection to a folder (Artifact database read with `out_dir`), then:

    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/merge_gold_reviews.py dev <export-dir>

- `confirmed` rows keep the draft label.
- `corrected` rows take the reviewer's class, INCI and DTXSID. The draft is kept in
  `draft_*` columns so every correction stays auditable.
- Corrected INCI names are checked against CosIng; unknown names are reported, not
  silently accepted.
Only reviewed rows become gold; the rest stay `draft`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "gold"


def load_reviews(export_dir: Path) -> dict[str, dict[str, Any]]:
    files = sorted(export_dir.rglob("*.json"))
    reviews: dict[str, dict[str, Any]] = {}
    for f in files:
        doc = json.loads(f.read_text())
        body = doc.get("data", doc) if isinstance(doc, dict) else {}
        gid = body.get("gold_id") or f.stem
        if body.get("decision") in ("confirmed", "corrected"):
            reviews[str(gid)] = body
    return reviews


def main() -> None:
    split, export_dir = sys.argv[1], Path(sys.argv[2])
    path = GOLD / f"{split}_labels.csv"
    labels = pd.read_csv(path, dtype=str, keep_default_na=False)
    reviews = load_reviews(export_dir)
    unknown = sorted(set(reviews) - set(labels["gold_id"]))
    if unknown:
        raise SystemExit(f"reviews for ids not in {path.name}: {unknown}")

    with duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True) as con:
        inci_names = {
            r[0].upper()
            for r in con.execute("select inci_name from staging.stg_cosing_ingredients").fetchall()
        }

    for col in ("draft_label_class", "draft_gold_inci", "draft_gold_dtxsid"):
        if col not in labels:
            labels[col] = ""
    problems: list[str] = []
    for i, row in labels.iterrows():
        r = reviews.get(row["gold_id"])
        if r is None:
            continue
        labels.at[i, "status"] = r["decision"]
        labels.at[i, "reviewer"] = r.get("reviewer") or "owner"
        labels.at[i, "reviewed_at"] = r.get("reviewed_at") or ""
        labels.at[i, "review_comment"] = r.get("comment") or ""
        if r["decision"] == "corrected":
            labels.at[i, "draft_label_class"] = row["label_class"]
            labels.at[i, "draft_gold_inci"] = row["gold_inci"]
            labels.at[i, "draft_gold_dtxsid"] = row["gold_dtxsid"]
            labels.at[i, "label_class"] = r.get("label_class") or ""
            labels.at[i, "gold_inci"] = (r.get("gold_inci") or "").upper()
            labels.at[i, "gold_dtxsid"] = r.get("gold_dtxsid") or ""
            inci = labels.at[i, "gold_inci"]
            if inci and inci not in inci_names:
                problems.append(f"{row['gold_id']}: corrected INCI {inci!r} is not in CosIng")
    labels.to_csv(path, index=False)
    summary = labels["status"].value_counts().to_dict()
    print(json.dumps({"file": path.name, "status_counts": summary, "problems": problems}, indent=2))


if __name__ == "__main__":
    main()
