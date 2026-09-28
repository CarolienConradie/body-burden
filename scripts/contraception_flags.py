"""Flag NHANES participants taking an oestrogen or progestogen, for the contraception comparison.

This is **exploratory** and sits outside the pre-registered analysis plan, which excludes these
people from every model. It exists to give a reader a ruler: environmental exposures are being
compared against hormones, and nobody has any sense of what a large hormonal difference looks
like. A hormonal contraceptive is a deliberate, well-understood one.

NHANES records the drug, never the reason it was prescribed. In women aged 20-49 an oestrogen or
progestogen is usually contraception, but this cannot be asserted per person, so the output is
named for the drug class rather than for a purpose.

    python scripts/contraception_flags.py
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "derived" / "contraception"
CLASSES = ("estrogen", "progestogen")

QUERY = """
    with listed as (
        select generic_name from seeds.sex_hormone_drugs
        where drug_class in ('estrogen', 'progestogen')
    ),
    taken as (
        select rx.cycle, rx.SEQN, lower(trim(part)) as drug
        from staging.stg_nhanes__rxq_rx rx,
             unnest(string_split(rx.RXDDRUG, ';')) as t(part)
        where rx.cycle in ('H', 'I') and rx.RXDDRUG is not null
    )
    select t.cycle, t.SEQN,
           count(*) > 0 as takes_sex_steroid,
           string_agg(distinct t.drug, '; ') as drugs
    from taken t
    join listed l on t.drug = l.generic_name or starts_with(t.drug, l.generic_name || ' ')
    group by 1, 2
"""


def main() -> None:
    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    flags = con.execute(QUERY).fetchdf()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "contraception_flags.csv"
    flags.to_csv(path, index=False)

    analytic = pd.read_parquet(
        ROOT / "data" / "derived" / "nhanes_analytic" / "nhanes_analytic.parquet"
    )
    women = analytic[
        (analytic["RIAGENDR"] == 2)
        & analytic["RIDAGEYR"].between(20, 49)
        & (analytic["WTSB2YR"] > 0)
        & ~analytic["excl_pregnant"]
        & ~analytic["excl_breastfeeding"]
    ]
    taking = women.merge(flags, on=["cycle", "SEQN"], how="left")
    n_taking = int(taking["takes_sex_steroid"].fillna(False).sum())
    print(f"wrote {path.relative_to(ROOT)}: {len(flags)} participants on a listed sex steroid")
    print(f"women 20-49 with a subsample-B weight, not pregnant or breastfeeding: {len(women)}")
    print(f"  of whom on an oestrogen or progestogen: {n_taking}")


if __name__ == "__main__":
    main()
