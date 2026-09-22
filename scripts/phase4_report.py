"""Phase 4 facts from the marts, written to docs/evidence/phase4.json.

BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/phase4_report.py
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "evidence" / "phase4.json"

QUERIES: dict[str, str] = {
    "match_confidence_by_mentions": """
        select match_confidence, count(*) as mentions,
               round(count(*) / sum(count(*)) over (), 4) as share
        from marts.fct_product_ingredient group by 1 order by 2 desc""",
    "toxcast_coverage": """
        select
          (select count(*) from marts.fct_product_ingredient) as mentions,
          (select count(*) from marts.fct_product_ingredient f
             where exists (select 1 from intermediate.int_cosing_dtxsid x
                           where x.substance_id = f.cosing_substance_id))
              as mentions_linked_to_toxcast,
          (select count(distinct dtxsid) from marts.mart_product_endocrine_profile)
              as toxcast_chemicals_in_products,
          (select count(*) from staging.stg_toxcast_cytotox) as toxcast_library_chemicals""",
    "endocrine_endpoints": """
        select endpoint_family, count(*) as endpoints from intermediate.int_endocrine_endpoints
        group by 1 order by 1""",
    "endocrine_endpoints_missing_from_export": """
        select count(*) as n from intermediate.int_endocrine_endpoints e
        where not exists (select 1 from staging.stg_toxcast_sample_hits s where s.aeid = e.aeid)""",
    "chemicals_in_products_by_family": """
        select endpoint_family,
               count(distinct dtxsid) as chemicals_tested,
               count(distinct dtxsid) filter (where n_endpoints_active > 0) as any_active,
               count(distinct dtxsid) filter (where n_endpoints_active_below_cytotox > 0)
                   as active_below_cytotox,
               count(distinct dtxsid) filter (where n_endpoints_specific_multi_sample > 0)
                   as specific_multi_sample
        from marts.mart_product_endocrine_profile
        where endpoint_family is not null group by 1 order by 1""",
    "products": """
        select count(*) as products,
               count(*) filter (where has_ingredient_list) as with_ingredient_list
        from marts.dim_product""",
    "products_with_specific_multi_sample_er_agonist": """
        select count(distinct product_id) as products
        from marts.mart_product_endocrine_profile
        where endpoint_family = 'ER_agonist' and n_endpoints_specific_multi_sample > 0""",
    "nhanes_parents": """
        select count(*) as parents,
               count(*) filter (where measured_in_nhanes and in_toxcast_library) as in_toxcast
        from marts.dim_chemical where measured_in_nhanes""",
    "reference_chemicals_er_agonist": """
        select c.chemical_name, e.n_endpoints_tested, e.n_endpoints_active,
               e.n_endpoints_active_below_cytotox, e.n_endpoints_specific_multi_sample,
               e.min_specific_ac50_um
        from marts.mart_chemical_endocrine_evidence e join marts.dim_chemical c using (dtxsid)
        where e.endpoint_family = 'ER_agonist' and c.chemical_name in
          ('17beta-Estradiol', 'Bisphenol A', 'Genistein', '2-Hydroxy-4-methoxybenzophenone',
           'Butylparaben', 'Methylparaben', 'Glycerol', 'Sucrose')
        order by c.chemical_name""",
}


def main() -> None:
    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    report: dict[str, Any] = {"run_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}
    for name, sql in QUERIES.items():
        cur = con.execute(sql)
        cols = [c[0] for c in cur.description]
        report[name] = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
    OUT.write_text(json.dumps(report, indent=2, default=str) + "\n")
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
