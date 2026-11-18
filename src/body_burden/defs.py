"""Dagster definitions: software-defined assets from raw download to dbt marts.

Partitioning:
- Open*Facts and CosIng publish full snapshots, so each run is a daily partition. Old
  dumps aren't served, so only today's partition can be materialised; backfilling a
  past date fails rather than mislabelling today's data.
- NHANES is partitioned by cycle (G = 2011-12, H = 2013-14, I = 2015-16).
- CSCP and ToxCast v4.3 are fixed releases (unpartitioned).
"""

# No `from __future__ import annotations` here: Dagster inspects the context annotation
# at runtime and rejects string annotations.
import datetime as dt
import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import dagster as dg
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

from body_burden import contracts
from body_burden.http import PoliteClient
from body_burden.ingest import cosing, cscp, nhanes, open_facts, toxcast, toxcast_pubchem
from body_burden.nhanes import assets as nhanes_assets
from body_burden.resolution import assets as resolution_assets
from body_burden.settings import DATA_DIR, DBT_DIR, LANDING_DIR, sources
from body_burden.storage import WriteResult, raw_path, write_parquet

# end_offset=1: the current (in-progress) day is a valid partition, since the snapshot is
# taken now rather than after the day closes.
SNAPSHOTS = dg.DailyPartitionsDefinition(start_date="2026-09-21", timezone="UTC", end_offset=1)
NHANES_CYCLES = dg.StaticPartitionsDefinition(["G", "H", "I"])


def _meta(results: list[WriteResult], **extra: Any) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "rows": sum(r.rows for r in results),
        "files": dg.MetadataValue.json(
            {r.path.name: {"rows": r.rows, "sha256": r.sha256} for r in results}
        ),
    }
    meta.update(extra)
    return meta


def _require_today(context: dg.AssetExecutionContext) -> str:
    key: str = context.partition_key
    today = dt.datetime.now(dt.UTC).date().isoformat()
    if key != today:
        raise dg.Failure(
            f"Partition {key} is not today ({today}). Upstream serves only the "
            "current snapshot, so past partitions can't be reproduced."
        )
    return key


def _open_facts_asset(name: str, source_key: str) -> dg.AssetsDefinition:
    @dg.asset(
        name=name,
        key_prefix="raw",
        partitions_def=SNAPSHOTS,
        group_name="products",
        kinds={"python", "parquet"},
        description=f"Daily snapshot of the {source_key} dump (ODbL).",
    )
    def _asset(context: dg.AssetExecutionContext) -> dg.MaterializeResult[Any]:
        snapshot = _require_today(context)
        url = sources()["product_catalogues"][source_key]["url"]
        with PoliteClient() as client:
            path = open_facts.download_dump(url, LANDING_DIR / name, client)
        raw = open_facts.read_dump(path)
        # Read before validation: pandera returns a frame without the reader's attrs.
        rejected_lines = int(raw.attrs.get("rejected_lines", 0))
        column_sources = dict(raw.attrs.get("column_sources", {}))
        df = contracts.OpenFactsProducts.validate(raw, lazy=True)
        result = write_parquet(df, raw_path(name, "products", {"snapshot_date": snapshot}))
        return dg.MaterializeResult(
            metadata=_meta(
                [result],
                with_ingredients=int(df["ingredients_text"].notna().sum()),
                url=url,
                rejected_lines=rejected_lines,
                column_sources=dg.MetadataValue.json(column_sources),
            )
        )

    return _asset


raw_open_beauty_facts = _open_facts_asset("open_beauty_facts", "open_beauty_facts")
raw_open_products_facts = _open_facts_asset("open_products_facts", "open_products_facts")


@dg.asset(
    key_prefix="raw",
    group_name="products",
    kinds={"python", "parquet"},
    description="California Safe Cosmetics Program reports (static CSV; no licence stated).",
)
def cscp_reports() -> dg.MaterializeResult[Any]:
    url = sources()["reported_chemicals"]["cscp_chemicals_in_cosmetics"]["url"]
    with PoliteClient() as client:
        df = contracts.CscpReports.validate(cscp.fetch_cscp(url, client), lazy=True)
    return dg.MaterializeResult(metadata=_meta([write_parquet(df, raw_path("cscp", "reports"))]))


COSING_TABLES = ("ingredient", "substance")


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            ["raw", "cosing", item],
            group_name="chemicals",
            kinds={"python", "parquet"},
            description=f"EU CosIng {item} records (CC BY 4.0).",
        )
        for item in COSING_TABLES
    ],
    partitions_def=SNAPSHOTS,
)
def cosing_records(context: dg.AssetExecutionContext) -> Iterator[dg.MaterializeResult[Any]]:
    snapshot = _require_today(context)
    cfg = sources()["ingredient_dictionaries"]["cosing"]
    with PoliteClient(min_interval_s=0.5) as client:
        api = cosing.CosingApi(cfg["url"], cfg["api_key_public"], client)
        for item in COSING_TABLES:
            df = contracts.CosingRecords.validate(cosing.fetch_item_type(api, item), lazy=True)
            result = write_parquet(df, raw_path("cosing", item, {"snapshot_date": snapshot}))
            yield dg.MaterializeResult(
                asset_key=["raw", "cosing", item],
                metadata=_meta([result], distinct_substance_ids=int(df["substanceId"].nunique())),
            )


TOXCAST_WORKBOOKS = ("assay_annotations", "assay_target_mappings", "cytotox")


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            ["raw", "toxcast", wb],
            group_name="chemicals",
            kinds={"python", "parquet"},
            description=f"ToxCast invitrodb v4.3 {wb.replace('_', ' ')} workbook (CC0).",
        )
        for wb in TOXCAST_WORKBOOKS
    ],
)
def toxcast_summary() -> Iterator[dg.MaterializeResult[Any]]:
    cfg = sources()["bioactivity"]["toxcast_invitrodb"]
    version = cfg["version"]
    with PoliteClient() as client:
        files = toxcast.list_files(cfg["clowder_api"], cfg["clowder_summary_dataset"], client)
        for wb in TOXCAST_WORKBOOKS:
            f = toxcast.pick(files, wb)
            path = toxcast.download(cfg["clowder_api"], f, LANDING_DIR / "toxcast", client)
            results = [
                write_parquet(
                    df, raw_path("toxcast", f"{wb}__{_slug(sheet)}", {"version": version})
                )
                for sheet, df in toxcast.read_workbook(path).items()
            ]
            yield dg.MaterializeResult(
                asset_key=["raw", "toxcast", wb],
                metadata=_meta(results, invitrodb_version=version, source_file=f.filename),
            )


@dg.asset(
    key=["raw", "toxcast", "sample_hits"],
    group_name="chemicals",
    kinds={"python", "parquet"},
    description="ToxCast v4.3 per-sample hit calls, AC50 and BMD for every assay endpoint, "
    "from the release's PubChem export (CC0). No curve-fit flags in this source.",
)
def toxcast_sample_hits() -> dg.MaterializeResult[Any]:
    cfg = sources()["bioactivity"]["toxcast_invitrodb"]
    version = cfg["version"]
    with PoliteClient() as client:
        files = toxcast.list_files(cfg["clowder_api"], cfg["clowder_summary_dataset"], client)
        f = next(
            x
            for x in files
            if x.filename.startswith("pubchem_invitrodb") and x.filename.endswith(".zip")
        )
        path = toxcast.download(cfg["clowder_api"], f, LANDING_DIR / "toxcast", client)
    df = contracts.ToxcastSampleHits.validate(toxcast_pubchem.read_export(path), lazy=True)
    result = write_parquet(df, raw_path("toxcast", "sample_hits", {"version": version}))
    return dg.MaterializeResult(
        metadata=_meta(
            [result],
            invitrodb_version=version,
            source_file=f.filename,
            endpoints=int(df["aeid"].nunique()),
            chemicals=int(df["dtxsid"].nunique()),
            rows_without_dtxsid=int(df["dtxsid"].isna().sum()),
        )
    )


# COTNAL (2011-12) carries serum cotinine like COT (2013-16); one asset covers both.
NHANES_ASSET_ALIASES = {"COTNAL": "COT"}


def _nhanes_table(file: str) -> str:
    stem = nhanes.stem(file)
    return NHANES_ASSET_ALIASES.get(stem, stem)


NHANES_TABLES = sorted(
    {
        _nhanes_table(f)
        for files in sources()["biomonitoring"]["nhanes"]["files"].values()
        for f in files
    }
)


@dg.multi_asset(
    specs=[
        # skippable: not every file exists in every cycle (e.g. THYROD only in 2011-12).
        dg.AssetSpec(
            ["raw", "nhanes", table],
            group_name="biomonitoring",
            kinds={"python", "parquet"},
            skippable=True,
            description=f"NHANES {table} files, one partition per cycle (public domain).",
        )
        for table in NHANES_TABLES
    ],
    partitions_def=NHANES_CYCLES,
)
def nhanes_files(context: dg.AssetExecutionContext) -> Iterator[dg.MaterializeResult[Any]]:
    cycle = context.partition_key
    cfg = sources()["biomonitoring"]["nhanes"]
    year = cfg["cycle_begin_year"][cycle]
    with PoliteClient(min_interval_s=0.3) as client:
        for file in cfg["files"][cycle]:
            path = nhanes.download_xpt(year, file, LANDING_DIR / "nhanes" / cycle, client)
            df = contracts.validate_nhanes(file, nhanes.read_xpt(path))
            result = write_parquet(df, raw_path("nhanes", nhanes.stem(file), {"cycle": cycle}))
            yield dg.MaterializeResult(
                asset_key=["raw", "nhanes", _nhanes_table(file)],
                metadata=_meta(
                    [result],
                    cycle=cycle,
                    begin_year=year,
                    file=file,
                    url=nhanes.file_url(year, file),
                ),
            )


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in text.lower()).strip("_")


# --- dbt -----------------------------------------------------------------------------------

# dbt views embed the parquet path when built; an absolute path keeps them queryable
# from any working directory.
os.environ.setdefault("BODY_BURDEN_DATA", str(DATA_DIR.resolve()))

# `dagster dev` prepares the dbt manifest through its own DbtCliResource, which looks for `dbt`
# on PATH rather than using the one configured below. Put the venv's bin directory on PATH so the
# UI loads without an activated shell; without this the code location fails and the asset graph
# comes up empty.
_VENV_BIN = str(Path(sys.executable).parent)
if _VENV_BIN not in os.environ.get("PATH", "").split(os.pathsep):
    os.environ["PATH"] = _VENV_BIN + os.pathsep + os.environ.get("PATH", "")

dbt_project = DbtProject(project_dir=DBT_DIR, profiles_dir=DBT_DIR)
dbt_project.prepare_if_dev()


@dbt_assets(manifest=dbt_project.manifest_path)
def warehouse(context: dg.AssetExecutionContext, dbt: DbtCliResource) -> Any:
    # `cautious` indirect selection runs a test only when every model it touches is in the
    # selection. dbt's default (`eager`) also runs tests that merely reference a selected model,
    # which pulls in relationship tests against models built later by Python assets - they then
    # fail on a clean checkout because the table does not exist yet.
    yield from dbt.cli(["build", "--indirect-selection", "cautious"], context=context).stream()


# --- jobs and schedules ---------------------------------------------------------------------

refresh_snapshots = dg.define_asset_job(
    "refresh_snapshots",
    selection=dg.AssetSelection.assets(
        raw_open_beauty_facts, raw_open_products_facts, cosing_records
    ),
    partitions_def=SNAPSHOTS,
)


@dg.schedule(job=refresh_snapshots, cron_schedule="0 3 * * 1", execution_timezone="UTC")
def weekly_refresh(context: dg.ScheduleEvaluationContext) -> dg.RunRequest:
    """Weekly is plenty: product catalogues change slowly, and it keeps load on the
    volunteer-run Open*Facts servers low."""
    day = context.scheduled_execution_time.date().isoformat()
    return dg.RunRequest(run_key=day, partition_key=day)


defs = dg.Definitions(
    assets=[
        raw_open_beauty_facts,
        raw_open_products_facts,
        cscp_reports,
        cosing_records,
        toxcast_summary,
        nhanes_files,
        toxcast_sample_hits,
        warehouse,
        *dg.load_assets_from_modules([resolution_assets, nhanes_assets]),
    ],
    jobs=[refresh_snapshots],
    schedules=[weekly_refresh],
    resources={
        "dbt": DbtCliResource(
            project_dir=dbt_project,
            profiles_dir=str(Path(DBT_DIR)),
            # The venv's dbt, so runs work without an activated shell.
            dbt_executable=str(Path(sys.executable).with_name("dbt")),
        )
    },
)
