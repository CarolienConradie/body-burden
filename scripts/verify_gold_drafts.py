"""Check Claude's draft gold labels against CosIng and PubChem, and attach identifiers.

For each draft (gold/<split>_labels.draft.py):
- `gold_inci` must exist in CosIng, which gives the substance id and any CAS numbers.
- DTXSID comes from PubChem synonyms, looked up two ways where possible: by the draft's
  query name, and by each CAS number CosIng lists for the INCI entry.
- Disagreements and misses become `flags` for the human reviewer. Nothing is silently
  resolved: when the two routes disagree, the CosIng-CAS route wins (it is tied to the
  INCI entry) and the row is flagged.

Writes gold/<split>_labels.csv (status = draft until the owner confirms each row).

    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/verify_gold_drafts.py [dev|test]
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from body_burden.ingest.pubchem import PubChem

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "gold"


def load_drafts(split: str) -> dict[str, tuple[str, str | None, str | None, str]]:
    spec = importlib.util.spec_from_file_location("drafts", GOLD / f"{split}_labels.draft.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    labels: dict[str, tuple[str, str | None, str | None, str]] = module.LABELS
    return labels


def main() -> None:
    split = sys.argv[1] if len(sys.argv) > 1 else "dev"
    drafts = load_drafts(split)
    strings_file = "test_strings.sealed.csv" if split == "test" else "dev_strings.csv"
    if split == "test" and not (ROOT / "config" / "resolution.frozen.json").exists():
        raise SystemExit("test labels are drafted only after the matcher is frozen (deviation 3)")
    dev = pd.read_csv(GOLD / strings_file)
    missing = set(dev["gold_id"]) ^ set(drafts)
    if missing:
        raise SystemExit(f"draft ids do not match the {split} split: {sorted(missing)}")

    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    cosing = con.execute(
        "select upper(inci_name) as inci, substance_id, casrn_list "
        "from staging.stg_cosing_ingredients"
    ).fetchdf()
    by_inci = {r.inci: r for r in cosing.itertuples()}
    pc = PubChem()

    rows: list[dict[str, Any]] = []
    for r in dev.itertuples():
        label_class, inci, query, note = drafts[r.gold_id]
        flags: list[str] = []
        substance_id, cosing_cas = None, []
        if inci:
            hit = by_inci.get(inci.upper())
            if hit is None:
                flags.append("INCI not found in CosIng")
            else:
                substance_id, cosing_cas = int(hit.substance_id), list(hit.casrn_list)

        by_name = pc.identity(query, with_title=True) if query else None
        by_cas = [pc.identity(cas, with_title=True) for cas in cosing_cas]
        dtx_name = by_name["dtxsids"][0] if by_name and by_name["dtxsids"] else None
        dtx_cas = next((i["dtxsids"][0] for i in by_cas if i["dtxsids"]), None)
        # Polymers, UVCBs and extracts live in PubChem Substance, not Compound, so a miss
        # only matters for defined chemicals.
        if label_class == "defined_chemical" and query and not (by_name and by_name["cid"]):
            flags.append("PubChem: query name not found")
        if dtx_name and dtx_cas and dtx_name != dtx_cas:
            flags.append(f"DTXSID differs: by name {dtx_name}, by CosIng CAS {dtx_cas}")
        if label_class == "defined_chemical" and not (dtx_name or dtx_cas):
            flags.append("defined chemical without a DTXSID in PubChem")
        gold_dtxsid = dtx_cas or dtx_name
        source = by_cas[0] if dtx_cas else by_name
        rows.append(
            {
                "gold_id": r.gold_id,
                "split": r.split,
                "frequency_stratum": r.frequency_stratum,
                "normalised_text": r.normalised_text,
                "example_raw_text": r.example_raw_text,
                "example_product_name": r.example_product_name,
                "label_class": label_class,
                "gold_inci": inci,
                "cosing_substance_id": substance_id,
                "gold_dtxsid": gold_dtxsid,
                "gold_casrn": (
                    cosing_cas[0]
                    if cosing_cas
                    else (by_name["casrns"][0] if by_name and by_name["casrns"] else None)
                ),
                "pubchem_cid": source["cid"] if source else None,
                "pubchem_title": source["title"] if source else None,
                "dtxsid_by_name": dtx_name,
                "dtxsid_by_cosing_cas": dtx_cas,
                "lookup_query": query,
                "flags": "; ".join(flags),
                "note": note,
                "drafted_by": "claude",
                "status": "draft",
                "reviewer": "",
                "reviewed_at": "",
                "review_comment": "",
            }
        )
    out = pd.DataFrame(rows)
    out.to_csv(GOLD / f"{split}_labels.csv", index=False)
    summary = {
        "rows": len(out),
        "by_class": out["label_class"].value_counts().to_dict(),
        "with_dtxsid": int(out["gold_dtxsid"].notna().sum()),
        "with_cosing_inci": int(out["cosing_substance_id"].notna().sum()),
        "resolvable": int((out["gold_dtxsid"].notna() | out["cosing_substance_id"].notna()).sum()),
        "flagged": int((out["flags"] != "").sum()),
    }
    (GOLD / f"{split}_labels_verification.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    for f in out[out["flags"] != ""].itertuples():
        print(f.gold_id, "|", f.normalised_text[:40], "|", f.flags)


if __name__ == "__main__":
    main()
