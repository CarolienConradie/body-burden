"""Export the explorer's data: small parquet files built from the marts.

Evidence stays at chemical level (joined in the browser), so nothing is repeated per
product. Output goes to explorer/data/, which is git-ignored; publish.yml can attach it to a
GitHub Release.

    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/export_explorer_data.py

`--public` builds the copy that is hosted for anyone to open (`make explorer-site`). It leaves
out what DATA_LICENSE.md does not clear for publication: the California Safe Cosmetics Program
counts, whose portal states no licence. Their columns stay, empty, so the page's queries still
run, and a chemical known only from those reports is dropped rather than shipped as a blank row.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "explorer" / "data"
# The three pre-registered outcomes, named the way the question pages name them.
PRIMARY_OUTCOMES = {"ln_TT": "testosterone", "ln_E2": "estradiol", "ln_SHBG": "SHBG"}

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


@dataclass(frozen=True)
class Withheld:
    """Columns one export leaves empty in the public build, and why."""

    columns: dict[str, str]  # column -> its SQL type, so the emptied column keeps its type
    reason: str
    keep_if: str  # what a row must still have once those columns are empty, or it says nothing


# The manifest carries this, so a reader of the data can see what is missing rather than assume
# it was never collected.
WITHHELD = {
    "regulation": Withheld(
        columns={
            "cscp_products": "bigint",
            "cscp_companies": "bigint",
            "cscp_chemical_name": "varchar",
        },
        reason=(
            "California Safe Cosmetics Program report counts: the CHHS portal states no licence, "
            "so they are kept for local use only (DATA_LICENSE.md)."
        ),
        keep_if="eu_annex is not null",
    ),
}


def public_query(name: str, sql: str) -> str:
    """The export's query with the withheld columns emptied and their only-rows dropped."""
    held = WITHHELD.get(name)
    if held is None:
        return sql
    nulls = ", ".join(f"null::{kind} as {col}" for col, kind in held.columns.items())
    return f"select * replace ({nulls}) from ({sql}) where {held.keep_if}"


def human_findings(
    evidence: Path = ROOT / "docs" / "evidence",
    results: Path = ROOT / "data" / "results",
    derived: Path = ROOT / "data" / "derived",
) -> dict[str, object]:
    """The other half of the project, in the numbers the evidence file already holds.

    The explorer shows laboratory hazard. On its own that is exactly the thing docs/ethics.md
    warns it could be misread as - a list of frightening products - so the page also carries what
    happened when the same chemicals were measured in people, including the null.
    """
    import pandas as pd

    phase5 = json.loads((evidence / "phase5.json").read_text())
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
    extra: dict[str, object] = {}
    contraception = results / "contraception.csv"
    if contraception.exists():
        by_outcome = {
            str(row["outcome"]): row for row in pd.read_csv(contraception).to_dict("records")
        }
        flags = pd.read_csv(derived / "contraception" / "contraception_flags.csv")
        for key, outcome in (("e2", "ln_E2"), ("shbg", "ln_SHBG"), ("tt", "ln_TT")):
            row = by_outcome[outcome]
            pct = float(row["pct_difference"])
            extra[f"{key}_pct"] = round(pct, 1)
            extra[f"{key}_abs"] = round(abs(pct), 1)
            extra[f"{key}_lo"] = round(float(row["pct_ci_low"]), 1)
            extra[f"{key}_hi"] = round(float(row["pct_ci_high"]), 1)
            # The direction is read off the sign, never written into the prose.
            extra[f"{key}_dir"] = "lower" if pct < 0 else "higher"
        e2 = by_outcome["ln_E2"]
        extra["contraception_n_on"] = int(e2["n_on_medication"])
        extra["contraception_n_women"] = int(e2["n_on_medication"] + e2["n_not_on_medication"])
        extra["contraception_flagged"] = len(flags)
    m1_path = results / "m1_single.csv"
    if m1_path.exists():
        m1_rows = pd.read_csv(m1_path)
        # The page reads "{biggest_analyte} against {biggest_outcome}, at {biggest_pct}% per
        # doubling", so only primary outcomes on the per-doubling (continuous) scale qualify.
        # A detected-vs-not estimate is on another scale and may not be the largest here.
        eligible = m1_rows[
            m1_rows["outcome"].isin(list(PRIMARY_OUTCOMES)) & (m1_rows["tier"] == "continuous")
        ]
        largest = int(np.nanargmax(eligible["pct_difference"].abs().to_numpy(dtype=float)))
        biggest = eligible.iloc[largest].to_dict()
        extra["biggest_analyte"] = str(biggest["analyte"])
        extra["biggest_outcome"] = PRIMARY_OUTCOMES[str(biggest["outcome"])]
        extra["biggest_pct"] = round(float(biggest["pct_difference"]), 1)
        extra["biggest_q"] = round(float(biggest["q_value"]), 2)

    # What the null rules out. Without this the panel says "none survived" and a reader cannot
    # tell whether that means "no effect" or "this study could not have seen one".
    mde = phase5.get("minimum_detectable_effect")
    if mde is not None:
        hormone_cells = [c for c in mde["by_cell"] if c["arm"] == "hormones"]
        best, worst = hormone_cells[0], hormone_cells[-1]
        extra["mde_best_pct"] = best["median_corrected_pct"]
        extra["mde_best_stratum"] = best["stratum"]
        extra["mde_best_matrix"] = best["matrix"]
        extra["mde_worst_pct"] = worst["median_corrected_pct"]
        extra["mde_worst_stratum"] = worst["stratum"]
        extra["mde_worst_matrix"] = worst["matrix"]
        # The hormone arm's own count. The overall total includes the thyroid arm, whose one
        # powered estimate has nothing to do with the sex hormones this panel is about.
        extra["mde_powered"] = mde["powered_for_observed_effect_by_arm"].get("hormones", 0)
        extra["mde_estimates"] = mde["hormone_arm_estimates"]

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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--public", action="store_true", help="leave out what is not cleared")
    parser.add_argument("--out", type=Path, default=OUT, help="where to write (explorer/data/)")
    args = parser.parse_args(argv)
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    manifest: dict[str, object] = {}
    for name, sql in EXPORTS.items():
        path = out / f"{name}.parquet"
        query = public_query(name, sql) if args.public else sql
        con.execute(f"copy ({query}) to '{path}' (format parquet, compression zstd)")
        rows = con.execute(f"select count(*) from '{path}'").fetchone()[0]  # type: ignore[index]
        manifest[name] = {"rows": rows, "bytes": path.stat().st_size}
    if args.public:
        manifest["withheld"] = {
            name: {"columns": list(held.columns), "reason": held.reason}
            for name, held in WITHHELD.items()
        }
    (out / "findings.json").write_text(json.dumps(human_findings(), indent=2) + "\n")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
