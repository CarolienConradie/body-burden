"""Data-quality facts about the staging layer, written to docs/evidence/phase2_quality.json.

Product and chemical tables only. NHANES is covered by check_nhanes_structure.py, which
stays blind to exposure and hormone values.

    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/phase2_quality_report.py
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "evidence" / "phase2_quality.json"
# California (CSCP) figures stay local: its portal states no licence, so DATA_LICENSE.md keeps
# them out of everything published, this repository's evidence files included.
LOCAL_OUT = ROOT / "data" / "results" / "phase2_quality_local.json"
LOCAL_ONLY = ("cscp", "cscp_invalid_cas_examples")

QUERIES: dict[str, str] = {
    "products": """
        select catalogue, count(*) as products,
               count(*) filter (where ingredients_text is not null) as with_ingredients_text,
               count(*) filter (where n_dump_copies > 1) as barcodes_duplicated_in_dump,
               min(snapshot_date)::varchar as snapshot_date
        from staging.stg_products group by catalogue order by catalogue""",
    "product_versions": """
        select count(*) as rows, count(distinct product_id) as products
        from intermediate.int_product_versions""",
    "cscp": """
        select count(*) as rows,
               count(*) filter (where casrn_raw is null) as cas_missing,
               count(*) filter (where casrn_raw is not null and casrn is null)
                   as cas_failing_check_digit,
               count(distinct casrn) as distinct_valid_cas,
               min(initial_date_reported)::varchar as first_report,
               max(initial_date_reported)::varchar as last_report
        from staging.stg_cscp_reports""",
    "cscp_invalid_cas_examples": """
        select distinct casrn_raw, chemical_name from staging.stg_cscp_reports
        where casrn_raw is not null and casrn is null order by 1 limit 10""",
    "cosing": """
        select 'ingredient' as item_type, count(*) as substances,
               sum(n_index_copies - 1) as duplicate_index_documents_collapsed,
               count(*) filter (where len(casrn_list) > 0) as with_cas,
               count(*) filter (where len(casrn_list) > 1) as with_multiple_cas,
               count(*) filter (where len(functions) = 0) as without_function
        from staging.stg_cosing_ingredients
        union all
        select 'substance', count(*), sum(n_index_copies - 1),
               count(*) filter (where len(casrn_list) > 0),
               count(*) filter (where len(casrn_list) > 1),
               count(*) filter (where len(functions) = 0)
        from staging.stg_cosing_substances""",
    "cosing_cas_check_digit": """
        with t as (select unnest(casrn_list) as cas from staging.stg_cosing_ingredients)
        select count(*) as cas_tokens,
               count(*) filter (where not (
                 list_sum(list_transform(range(1, length(replace(cas, '-', ''))),
                   i -> i * cast(substr(reverse(replace(cas, '-', '')), i + 1, 1) as integer))) % 10
                 = cast(right(cas, 1) as integer))) as failing_check_digit
        from t""",
    "toxcast": """
        select (select count(*) from staging.stg_toxcast_assay_endpoints) as assay_endpoints,
               (select count(*) from staging.stg_toxcast_assay_endpoints
                 where intended_target_family ilike '%nuclear receptor%')
                   as nuclear_receptor_endpoints,
               (select count(distinct aeid) from staging.stg_toxcast_assay_targets
                 where gene_symbol in ('ESR1', 'ESR2', 'AR')) as er_ar_target_endpoints,
               (select count(*) from staging.stg_toxcast_cytotox) as chemicals_with_cytotox""",
    "nhanes_analyte_map": """
        select matrix, chemical_class, count(*) as variables,
               count(distinct parent_name) as parents,
               count(*) filter (where not parent_specific) as non_specific
        from seeds.nhanes_analyte_map group by all order by 1, 2""",
}


def main() -> None:
    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    report: dict[str, Any] = {"run_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}
    for name, sql in QUERIES.items():
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        report[name] = [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]
    local = {"run_at_utc": report["run_at_utc"]}
    local.update({k: report.pop(k) for k in LOCAL_ONLY})
    OUT.write_text(json.dumps(report, indent=2, default=str))
    LOCAL_OUT.parent.mkdir(parents=True, exist_ok=True)
    LOCAL_OUT.write_text(json.dumps(local, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
