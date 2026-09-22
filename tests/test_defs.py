"""The Dagster graph loads and wires raw assets into dbt."""

from __future__ import annotations

import dagster as dg
import pytest

from body_burden import defs


def test_definitions_load_with_expected_raw_assets() -> None:
    keys = {k.to_user_string() for k in defs.defs.resolve_asset_graph().get_all_asset_keys()}
    assert {
        "raw/open_beauty_facts",
        "raw/open_products_facts",
        "raw/cscp_reports",
        "raw/cosing/ingredient",
        "raw/toxcast/cytotox",
        "raw/nhanes/DEMO",
        "raw/nhanes/THYROD",
    } <= keys


def test_dbt_sources_depend_on_raw_assets() -> None:
    graph = defs.defs.resolve_asset_graph()
    stg = dg.AssetKey(["staging", "stg_nhanes__demo"])
    assert dg.AssetKey(["raw", "nhanes", "DEMO"]) in graph.get(stg).parent_keys


def test_past_snapshot_partitions_are_refused() -> None:
    context = dg.build_asset_context(partition_key="2026-09-21")
    context_today = dg.build_asset_context(
        partition_key=__import__("datetime")
        .datetime.now(__import__("datetime").UTC)
        .date()
        .isoformat()
    )
    assert defs._require_today(context_today)
    if context.partition_key != context_today.partition_key:
        with pytest.raises(dg.Failure, match="not today"):
            defs._require_today(context)
