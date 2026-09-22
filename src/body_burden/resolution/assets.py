"""Dagster assets for entity resolution. They read dbt staging from the warehouse and
write parquet back to data/derived, which dbt then reads as sources."""

# No `from __future__ import annotations`: Dagster inspects annotations at runtime.
from typing import Any

import dagster as dg
import duckdb
import pandas as pd

from body_burden.resolution.parse import PARSER_VERSION, normalise, split_ingredients
from body_burden.settings import DATA_DIR, WAREHOUSE
from body_burden.storage import write_parquet

DERIVED_DIR = DATA_DIR / "derived"


def derived_path(table: str, **partition: str) -> Any:
    path = DERIVED_DIR / table
    for key, value in partition.items():
        path = path / f"{key}={value}"
    return path / f"{table}.parquet"


def read_warehouse(sql: str) -> pd.DataFrame:
    with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
        return con.execute(sql).fetchdf()


@dg.asset(
    key=["derived", "ingredient_mentions"],
    deps=[dg.AssetKey(["staging", "stg_products"])],
    group_name="resolution",
    kinds={"python", "parquet"},
    description="One row per product x ingredient mention, parsed and normalised "
    f"(parser {PARSER_VERSION}).",
)
def ingredient_mentions() -> dg.MaterializeResult[Any]:
    products = read_warehouse(
        "select product_id, ingredients_text from staging.stg_products "
        "where ingredients_text is not null"
    )
    rows = []
    for pid, text in products.itertuples(index=False):
        for m in split_ingredients(text):
            key = normalise(m.raw_text)
            if key:
                rows.append((pid, m.position, m.raw_text, key, m.may_contain))
    df = pd.DataFrame(
        rows, columns=["product_id", "position", "raw_text", "normalised_text", "may_contain"]
    )
    df["parser_version"] = PARSER_VERSION
    result = write_parquet(df, derived_path("ingredient_mentions", parser_version=PARSER_VERSION))
    return dg.MaterializeResult(
        metadata={
            "rows": result.rows,
            "products": int(df["product_id"].nunique()),
            "distinct_keys": int(df["normalised_text"].nunique()),
            "sha256": result.sha256,
        }
    )


@dg.asset(
    key=["derived", "ingredient_resolution"],
    deps=[
        dg.AssetKey(["intermediate", "int_ingredient_strings"]),
        dg.AssetKey(["staging", "stg_cosing_ingredients"]),
    ],
    group_name="resolution",
    kinds={"python", "parquet"},
    description="Every distinct ingredient string resolved by the staged matcher "
    "(exact -> synonym -> fuzzy -> embedding). Uses the frozen config once it exists.",
)
def ingredient_resolution() -> dg.MaterializeResult[Any]:
    import dataclasses
    import json
    import os

    from body_burden.ingest.pubchem import PubChem
    from body_burden.resolution import dictionary, embedding, identity, matchers
    from body_burden.settings import ROOT

    frozen = ROOT / "config" / "resolution.frozen.json"
    tuned = ROOT / "config" / "resolution.json"
    if frozen.exists():
        cfg_dict = json.loads(frozen.read_text())["config"]
        status = "frozen"
    elif tuned.exists():
        cfg_dict, status = json.loads(tuned.read_text()), "tuned-not-frozen"
    else:
        cfg_dict, status = {}, "defaults-untuned"
    if os.environ.get("BODY_BURDEN_OFFLINE"):
        # No network lookups (CI smoke runs): the PubChem route is skipped and labelled so.
        cfg_dict = {**cfg_dict, "pubchem_enabled": False}
        status += "+offline"
    cfg = matchers.MatcherConfig(**cfg_dict)

    strings = read_warehouse(
        "select normalised_text, n_products from intermediate.int_ingredient_strings"
    )
    cosing = read_warehouse(
        "select substance_id, inci_name, inci_usa_name, inn_name, ph_eur_name, "
        "chemical_name, casrn_list from staging.stg_cosing_ingredients"
    )
    d = dictionary.build(cosing, ROOT / "config" / "resolution_synonyms.yaml")
    pc = PubChem() if cfg.pubchem_enabled else None
    stage4 = embedding.build_stage(d, cfg, DATA_DIR / "cache" / "embeddings")
    if cfg.embedding_enabled and stage4 is None:
        status += "+no-embedding-installed"
    preds = matchers.resolve(
        d,
        strings["normalised_text"].tolist(),
        cfg,
        pc,
        n_products=strings["n_products"].astype(int).tolist(),
        embedding=stage4,
    )
    if pc is not None:
        preds = identity.attach_dtxsids(d, preds, pc)
    df = pd.DataFrame([dataclasses.asdict(p) for p in preds])
    df["matcher_status"] = status
    result = write_parquet(df, derived_path("ingredient_resolution"))
    counts = {str(k): int(v) for k, v in df["stage"].fillna("abstained").value_counts().items()}
    return dg.MaterializeResult(
        metadata={
            "rows": result.rows,
            "by_stage": dg.MetadataValue.json(counts),
            "matcher_status": status,
            "sha256": result.sha256,
        }
    )


@dg.asset(
    key=["derived", "nhanes_parent_identity"],
    deps=[dg.AssetKey(["seeds", "nhanes_analyte_map"])],
    group_name="biomonitoring",
    kinds={"python", "parquet"},
    description="DTXSID for each parent chemical in the NHANES analyte map, looked up in "
    "PubChem by name (never typed by hand).",
)
def nhanes_parent_identity() -> dg.MaterializeResult[Any]:
    from body_burden.ingest.pubchem import PubChem

    parents = read_warehouse("select distinct parent_name from seeds.nhanes_analyte_map")
    pc = PubChem()
    rows = []
    for name in parents["parent_name"]:
        ident = pc.identity(str(name), with_title=True)
        dtxsids = list(ident.get("dtxsids") or [])
        rows.append(
            {
                "parent_name": name,
                "pubchem_cid": ident.get("cid"),
                "pubchem_title": ident.get("title"),
                "dtxsid": dtxsids[0] if dtxsids else None,
                "n_dtxsids": len(dtxsids),
            }
        )
    df = pd.DataFrame(rows)
    result = write_parquet(df, derived_path("nhanes_parent_identity"))
    return dg.MaterializeResult(
        metadata={
            "parents": len(df),
            "with_dtxsid": int(df["dtxsid"].notna().sum()),
            "sha256": result.sha256,
        }
    )
