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
    # What other people have already decided about these chemicals. This is the only honest
    # answer to "how harmful is it": not a score of ours, but the EU cosmetic-regulation annexes
    # and California's reporting programme, each citable and each with its own meaning.
    # A chemical can appear under several CosIng entries, so the most restrictive annex wins:
    # II (prohibited) > III (restricted) > V (preservatives) > VI (UV filters) > IV (colorants).
    "regulation": """
        with cosing as (
            select ch.dtxsid,
                   min(case c.annex_number when 'II' then 1 when 'III' then 2 when 'V' then 3
                                           when 'VI' then 4 when 'IV' then 5 end) as rank,
                   max(c.maximum_concentration) as max_concentration,
                   max(c.wording_of_conditions) as conditions,
                   max(c.other_restrictions) as other_restrictions,
                   max(c.sccs_opinion) as sccs_opinion,
                   max(c.url) as cosing_url,
                   count(*) as cosing_entries
            from marts.dim_chemical ch
            join staging.stg_cosing_substances c on list_contains(c.casrn_list, ch.casrn)
            where c.annex_number is not null
            group by 1),
        california as (
            select ch.dtxsid,
                   count(distinct r.cdph_id) as cscp_products,
                   count(distinct r.company_name) as cscp_companies,
                   min(r.chemical_name) as cscp_chemical_name
            from marts.dim_chemical ch
            join staging.stg_cscp_reports r on r.casrn = ch.casrn
            group by 1)
        select coalesce(g.dtxsid, ca.dtxsid) as dtxsid,
               case g.rank when 1 then 'II' when 2 then 'III' when 3 then 'V'
                           when 4 then 'VI' when 5 then 'IV' end as eu_annex,
               g.max_concentration, g.conditions, g.other_restrictions, g.sccs_opinion,
               g.cosing_url, g.cosing_entries,
               ca.cscp_products, ca.cscp_companies, ca.cscp_chemical_name
        from cosing g
        full outer join california ca on ca.dtxsid = g.dtxsid
        where coalesce(g.dtxsid, ca.dtxsid) in (
            select dtxsid from marts.dim_chemical
            where dtxsid in (select distinct dtxsid from marts.mart_product_endocrine_profile)
               or measured_in_nhanes)""",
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
    import pandas as pd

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
    # The contraception comparison (exploratory, r/contraception.R) is what gives a reader a
    # sense of scale for every other number on the page, so the page needs its figures too.
    results = ROOT / "data" / "results"
    extra: dict[str, object] = {}
    contraception = results / "contraception.csv"
    if contraception.exists():
        rows = pd.read_csv(contraception).set_index("outcome")
        flags = pd.read_csv(ROOT / "data" / "derived" / "contraception" / "contraception_flags.csv")
        for key, outcome in (("e2", "ln_E2"), ("shbg", "ln_SHBG"), ("tt", "ln_TT")):
            row = rows.loc[outcome]
            extra[f"{key}_pct"] = round(float(row["pct_difference"]), 1)
            extra[f"{key}_abs"] = round(abs(float(row["pct_difference"])), 1)
            extra[f"{key}_lo"] = round(float(row["pct_ci_low"]), 1)
            extra[f"{key}_hi"] = round(float(row["pct_ci_high"]), 1)
            # The direction is read off the sign, never written into the prose.
            extra[f"{key}_dir"] = "lower" if row["pct_difference"] < 0 else "higher"
        extra["contraception_n_on"] = int(rows.loc["ln_E2", "n_on_medication"])
        extra["contraception_n_women"] = int(
            rows.loc["ln_E2", "n_on_medication"] + rows.loc["ln_E2", "n_not_on_medication"]
        )
        extra["contraception_flagged"] = len(flags)
    m1_path = results / "m1_single.csv"
    if m1_path.exists():
        primary = pd.read_csv(m1_path)
        primary = primary[primary["outcome"].isin(["ln_TT", "ln_E2", "ln_SHBG"])]
        biggest = primary.loc[primary["pct_difference"].abs().idxmax()]
        extra["biggest_analyte"] = str(biggest["analyte"])
        extra["biggest_pct"] = round(float(biggest["pct_difference"]), 1)
        extra["biggest_q"] = round(float(biggest["q_value"]), 2)

    return {
        **extra,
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
