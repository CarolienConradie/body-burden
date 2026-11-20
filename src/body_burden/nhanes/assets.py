"""Dagster assets that assemble the NHANES analytic datasets.

They join the staged NHANES files, derive the exposures, exclusions and strata the plan
defines, and write parquet plus CSV (the CSV is what the R analysis reads). Hormone and
thyroid values are passed through untouched: nothing here summarises an outcome.

Which file holds which variable differs by cycle, so every column list below was read off the
raw files rather than assumed:
  * 2013-16 creatinine is taken from ALB_CR (EPHPP carries it in 2013-14 only);
  * 2013-14 has no PFOA or PFOS in PFAS at all - they are in the SSPFAS subsample, as linear
    and branched isomers, with their own weight, so they serve sensitivity S8 only;
  * 2015-16 measures PFOA and PFOS as isomers in PFAS itself;
  * 2011-12 cotinine sits in COTNAL and creatinine in EPH.
"""

# No `from __future__ import annotations`: Dagster inspects annotations at runtime.
from typing import Any

import dagster as dg
import pandas as pd

from body_burden.ingest.pubchem_properties import PubChemProperties
from body_burden.nhanes import analytic
from body_burden.resolution.assets import derived_path, read_warehouse
from body_burden.storage import write_parquet

DEMO = [
    "RIAGENDR",
    "RIDAGEYR",
    "RIDRETH3",
    "INDFMPIR",
    "DMDEDUC2",
    "RIDEXPRG",
    "RIDEXMON",
    "SDMVPSU",
    "SDMVSTRA",
    "WTMEC2YR",
]
PHENOLS = [
    "URXBP3",
    "URXBPH",
    "URXBPS",
    "URXBPF",
    "URXTRS",
    "URXMPB",
    "URXEPB",
    "URXPPB",
    "URXBUP",
    "URX14D",
    "URXDCB",
]
PHTHALATES = [c for c in analytic.URINARY if c not in PHENOLS] + list(analytic.DEHP_METABOLITES)
# 2011-12 (thyroid arm): fewer phenols, no bisphenol S or F, PFAS as totals not isomers.
G_PHENOLS = ["URXBP3", "URXBPH", "URXTRS", "URXMPB", "URXEPB", "URXPPB", "URXBUP"]
G_DICHLOROPHENOLS = ["URX14D", "URXDCB"]
G_PHTHALATES = [
    "URXMEP",
    "URXMBP",
    "URXMIB",
    "URXMZP",
    "URXMC1",
    "URXCNP",
    "URXCOP",
    *analytic.DEHP_METABOLITES,
]
G_PFAS = ["LBXPFOA", "LBXPFOS", "LBXPFHS", "LBXPFNA", "LBXPFDE", "LBXPFUA"]
THYROID_OUTCOMES = ["LBXTSH1", "LBXT4F", "LBXTT4", "LBXT3F", "LBXTT3"]


def with_flags(columns: list[str]) -> str:
    """Value columns plus their LOD comment columns, as a select list."""
    return ", ".join(sorted(columns + [analytic.lod_flag_column(c) for c in columns]))


def staged(table: str, columns: str, cycles: tuple[str, ...]) -> pd.DataFrame:
    quoted = ", ".join(f"'{c}'" for c in cycles)
    return read_warehouse(
        f"select cycle, SEQN, {columns} from staging.stg_nhanes__{table} where cycle in ({quoted})"
    )


def drug_flag(cycles: tuple[str, ...], seed: str, column: str) -> pd.DataFrame:
    """One row per participant: did they report a listed drug in the past 30 days? (C7)"""
    rx = staged("rxq_rx", "RXDDRUG", cycles)
    names = read_warehouse(f"select generic_name from seeds.{seed}")["generic_name"]
    rx[column] = analytic.drug_matches(rx["RXDDRUG"], names)
    return rx.groupby(["cycle", "SEQN"])[column].any().reset_index()


def merge(frames: list[pd.DataFrame]) -> pd.DataFrame:
    out = frames[0]
    for frame in frames[1:]:
        out = out.merge(frame, on=["cycle", "SEQN"], how="left", validate="one_to_one")
    return out


def dehp_molar_masses() -> dict[str, dict[str, Any]]:
    """Molar masses come from PubChem, not from constants typed into this file."""
    pubchem = PubChemProperties()
    names = {
        "URXMHP": "mono(2-ethylhexyl) phthalate",
        "URXMHH": "mono(2-ethyl-5-hydroxyhexyl) phthalate",
        "URXMOH": "mono(2-ethyl-5-oxohexyl) phthalate",
        "URXECP": "mono(2-ethyl-5-carboxypentyl) phthalate",
    }
    return {column: pubchem.molar_mass(name) for column, name in names.items()}


def add_sum_dehp(df: pd.DataFrame) -> dict[str, dict[str, Any]]:
    masses = dehp_molar_masses()
    df["sumDEHP"], df["sumDEHP_detected"] = analytic.molar_sum(
        df, {column: float(m["molar_mass"]) for column, m in masses.items()}
    )
    return masses


def write(df: pd.DataFrame, table: str, meta: dict[str, Any]) -> dg.MaterializeResult[Any]:
    """Parquet for the warehouse, CSV for R (survey, gWQS, qgcomp and BKMR read the CSV)."""
    written = write_parquet(df, derived_path(f"nhanes_{table}"))
    csv_path = written.path.with_suffix(".csv")
    df.to_csv(csv_path, index=False)
    return dg.MaterializeResult(
        metadata={
            "rows": written.rows,
            "columns": len(df.columns),
            "sha256": written.sha256,
            "csv": str(csv_path),
            **meta,
        }
    )


@dg.asset(
    key=["derived", "nhanes_analytic"],
    deps=[
        dg.AssetKey(["staging", f"stg_nhanes__{t}"])
        for t in (
            "demo",
            "tst",
            "ephpp",
            "phthte",
            "pfas",
            "sspfas",
            "alb_cr",
            "rhq",
            "bmx",
            "cot",
            "fastqx",
            "ucpreg",
            "rxq_rx",
        )
    ]
    + [dg.AssetKey(["seeds", "sex_hormone_drugs"])],
    group_name="biomonitoring",
    kinds={"python", "parquet"},
    description="NHANES 2013-16 analytic table: survey design, covariates, exposures, "
    "exclusions and strata per the pre-registered plan. One row per participant.",
)
def nhanes_analytic() -> dg.MaterializeResult[Any]:
    cycles = ("H", "I")
    df = merge(
        [
            staged("demo", ", ".join(DEMO), cycles),
            staged("ephpp", "WTSB2YR, " + with_flags(PHENOLS), cycles),
            staged("phthte", with_flags(PHTHALATES), cycles),
            staged(
                "pfas",
                with_flags(
                    list(analytic.SERUM_SINGLE)
                    + list(analytic.PFOA_ISOMERS)
                    + list(analytic.PFOS_ISOMERS)
                ),
                ("I",),
            ),
            staged(
                "sspfas",
                "WTSSBH2Y, " + with_flags(list(analytic.SSPFAS_PFOA) + list(analytic.SSPFAS_PFOS)),
                ("H",),
            ),
            staged("tst", "LBXTST, LBDTSTLC, LBXEST, LBDESTLC, LBXSHBG, LBDSHGLC", cycles),
            staged("alb_cr", "URXUCR", cycles),
            staged("rhq", "RHQ031, RHD043, RHQ305", cycles),
            staged("bmx", "BMXBMI", cycles),
            staged("cot", "LBXCOT, LBDCOTLC", cycles),
            staged("fastqx", "PHDSESN", cycles),
            staged("ucpreg", "URXPREG", cycles),
            drug_flag(cycles, "sex_hormone_drugs", "uses_sex_hormone_drug"),
        ]
    )

    masses = add_sum_dehp(df)
    df["PFOA"], df["PFOA_detected"] = analytic.isomer_sum(df, analytic.PFOA_ISOMERS)
    df["PFOS"], df["PFOS_detected"] = analytic.isomer_sum(df, analytic.PFOS_ISOMERS)
    df["PFOA_ss"], df["PFOA_ss_detected"] = analytic.isomer_sum(df, analytic.SSPFAS_PFOA)
    df["PFOS_ss"], df["PFOS_ss_detected"] = analytic.isomer_sum(df, analytic.SSPFAS_PFOS)
    for column in list(analytic.URINARY) + list(analytic.SERUM_SINGLE):
        df[column + "_detected"] = analytic.detected(df, column)

    # Exclusions 1-3 (plan section 3). RHD043 = 1 (no periods because of pregnancy) is left out
    # on purpose: the plan names RIDEXPRG and the urine test, and this stays faithful to it.
    df["uses_sex_hormone_drug"] = df["uses_sex_hormone_drug"].fillna(False).astype(bool)
    df["excl_pregnant"] = (df["RIDEXPRG"] == 1) | (df["URXPREG"] == 1)
    df["excl_breastfeeding"] = df["RHD043"] == 2
    df["excluded"] = df["excl_pregnant"] | df["excl_breastfeeding"] | df["uses_sex_hormone_drug"]

    df["menopausal_status"] = analytic.menopausal_status(
        df["RHQ031"], df["RHD043"], df["RHQ305"], df["RIDAGEYR"]
    )
    df["hysterectomy_ovaries_kept"] = analytic.hysterectomy_ovaries_kept(
        df["RHQ031"], df["RHD043"], df["RHQ305"], df["RIDAGEYR"]
    )
    women = df["RIAGENDR"] == 2
    df["stratum"] = pd.Series(pd.NA, index=df.index, dtype="object")
    df.loc[df["RIAGENDR"] == 1, "stratum"] = "men"
    for status, name in (
        ("pre", "premenopausal"),
        ("post", "postmenopausal"),
        ("unknown", "women_unknown_status"),
    ):
        df.loc[women & (df["menopausal_status"] == status), "stratum"] = name

    # Section 8: pooling two cycles halves the subsample-B weight; single-cycle models (serum
    # PFAS) use the cycle weight as published.
    df["wt_pooled"] = df["WTSB2YR"] / 2
    df["wt_cycle"] = df["WTSB2YR"]
    df["has_hormone"] = df[["LBXTST", "LBXEST", "LBXSHBG"]].notna().any(axis=1)
    df["in_analytic_sample"] = (
        (df["RIDAGEYR"] >= 20) & (df["WTSB2YR"] > 0) & df["has_hormone"] & ~df["excluded"]
    )

    return write(
        df,
        "analytic",
        {
            "in_analytic_sample": int(df["in_analytic_sample"].sum()),
            "by_stratum": dg.MetadataValue.json(
                df.loc[df["in_analytic_sample"], "stratum"].value_counts().to_dict()
            ),
            "dehp_molar_masses": dg.MetadataValue.json(masses),
            "excluded_pregnant": int(df["excl_pregnant"].sum()),
            "excluded_breastfeeding": int(df["excl_breastfeeding"].sum()),
            "excluded_sex_hormone_drugs": int(df["uses_sex_hormone_drug"].sum()),
        },
    )


@dg.asset(
    key=["derived", "nhanes_thyroid"],
    deps=[
        dg.AssetKey(["staging", f"stg_nhanes__{t}"])
        for t in (
            "demo",
            "thyrod",
            "eph",
            "pp",
            "pfc",
            "phthte",
            "bmx",
            "cot",
            "fastqx",
            "ucpreg",
            "rxq_rx",
        )
    ]
    + [dg.AssetKey(["seeds", "thyroid_drugs"])],
    group_name="biomonitoring",
    kinds={"python", "parquet"},
    description="NHANES 2011-12 thyroid-arm table (plan question 4, clarification C12).",
)
def nhanes_thyroid() -> dg.MaterializeResult[Any]:
    cycles = ("G",)
    df = merge(
        [
            staged("demo", ", ".join(DEMO), cycles),
            staged(
                "thyrod", "WTSA2YR, " + ", ".join(THYROID_OUTCOMES) + ", LBXTPO, LBXATG", cycles
            ),
            staged("eph", "URXUCR, " + with_flags(G_PHENOLS), cycles),
            staged("pp", with_flags(G_DICHLOROPHENOLS), cycles),
            staged("phthte", with_flags(G_PHTHALATES), cycles),
            staged("pfc", with_flags(G_PFAS), cycles),
            staged("bmx", "BMXBMI", cycles),
            staged("cot", "LBXCOT, LBDCOTLC", cycles),
            staged("fastqx", "PHDSESN", cycles),
            staged("ucpreg", "URXPREG", cycles),
            drug_flag(cycles, "thyroid_drugs", "uses_thyroid_drug"),
        ]
    )

    add_sum_dehp(df)
    for column in G_PHENOLS + G_DICHLOROPHENOLS + G_PHTHALATES + G_PFAS:
        df[column + "_detected"] = analytic.detected(df, column)

    df["uses_thyroid_drug"] = df["uses_thyroid_drug"].fillna(False).astype(bool)
    df["excl_pregnant"] = (df["RIDEXPRG"] == 1) | (df["URXPREG"] == 1)
    # Deviation 7: autoantibody positive is TgAb >= 4.0 or TPOAb >= 9.0 IU/mL, the reference
    # ranges printed in the CDC 2011-12 laboratory procedure manual.
    df["antibody_positive"] = (df["LBXATG"] >= 4.0) | (df["LBXTPO"] >= 9.0)
    df["excluded"] = df["excl_pregnant"] | df["uses_thyroid_drug"] | df["antibody_positive"]
    df["has_thyroid"] = df[THYROID_OUTCOMES].notna().any(axis=1)
    df["wt_cycle"] = df["WTSA2YR"]
    df["stratum"] = df["RIAGENDR"].map({1: "men", 2: "women"}).astype("object")
    df["in_analytic_sample"] = (
        (df["RIDAGEYR"] >= 20) & (df["WTSA2YR"] > 0) & df["has_thyroid"] & ~df["excluded"]
    )

    return write(
        df,
        "thyroid",
        {
            "in_analytic_sample": int(df["in_analytic_sample"].sum()),
            "excluded_pregnant": int(df["excl_pregnant"].sum()),
            "excluded_thyroid_drugs": int(df["uses_thyroid_drug"].sum()),
            "excluded_antibody_positive": int(df["antibody_positive"].sum()),
        },
    )
