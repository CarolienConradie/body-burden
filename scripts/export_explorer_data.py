"""Export the explorer's data: small parquet files built from the marts.

Evidence stays at chemical level (joined in the browser), so nothing is repeated per
product. Output goes to explorer/data/, which is git-ignored and published as a release
asset instead.

    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/export_explorer_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "explorer" / "data"

EXPORTS = {
    "products": """
        select product_id, catalogue, code, product_name, brands, countries
        from marts.dim_product where has_ingredient_list""",
    "ingredients": """
        select f.product_id, f.position, f.raw_text, f.inci, f.match_stage, f.match_confidence,
               f.may_contain, f.entity_class,
               (select list(distinct x.dtxsid order by x.dtxsid)
                from intermediate.int_cosing_dtxsid x
                where x.substance_id = f.cosing_substance_id) as dtxsids
        from marts.fct_product_ingredient f""",
    "chemicals": """
        select c.* from marts.dim_chemical c
        where c.dtxsid in (select distinct dtxsid from marts.mart_product_endocrine_profile)
           or c.measured_in_nhanes""",
    "evidence": """
        select e.* from marts.mart_chemical_endocrine_evidence e
        where e.dtxsid in (
            select dtxsid from marts.dim_chemical
            where dtxsid in (select distinct dtxsid from marts.mart_product_endocrine_profile)
               or measured_in_nhanes)""",
}


def human_findings() -> dict[str, object]:
    """The other half of the project, in the numbers the evidence file already holds.

    The explorer shows laboratory hazard. On its own that is exactly the thing docs/ethics.md
    warns it could be misread as - a list of frightening products - so the page also carries what
    happened when the same chemicals were measured in people, including the null.
    """
    phase5 = json.loads((ROOT / "docs" / "evidence" / "phase5.json").read_text())
    m1 = phase5["m1_single_chemical"]
    sunscreen = phase5["sunscreen_bp3"]
    median = next(
        row
        for row in sunscreen["percentiles"]
        if row["percentile"] == "P50" and row["measure"] == "BP-3 (ng/mL)"
    )
    p95 = next(
        row
        for row in sunscreen["percentiles"]
        if row["percentile"] == "P95" and row["measure"] == "BP-3 (ng/mL)"
    )
    return {
        "participants": phase5["samples"]["hormone_urinary_2013_16"],
        "estimates": m1["primary_estimates"],
        "survive_correction": m1["survive_bh"],
        "nominally_significant": m1["nominally_significant"],
        "expected_by_chance": m1["expected_by_chance"],
        "smallest_q": m1["smallest_q"],
        "validation_checks": phase5["validation"]["checks"],
        "validation_failed": phase5["validation"]["failed"],
        "bp3_median_ng_ml": median["estimate"],
        "bp3_p95_ng_ml": p95["estimate"],
        "bp3_n": sunscreen["n_measured"],
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    manifest = {}
    for name, sql in EXPORTS.items():
        path = OUT / f"{name}.parquet"
        con.execute(f"copy ({sql}) to '{path}' (format parquet, compression zstd)")
        rows = con.execute(f"select count(*) from '{path}'").fetchone()[0]  # type: ignore[index]
        manifest[name] = {"rows": rows, "bytes": path.stat().st_size}
    (OUT / "findings.json").write_text(json.dumps(human_findings(), indent=2) + "\n")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
