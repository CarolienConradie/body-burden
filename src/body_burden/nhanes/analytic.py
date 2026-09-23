"""Derivations for the NHANES analytic datasets (analysis plan sections 3-8, clarifications C7-C12).

Pure functions over pandas frames, unit-tested in tests/test_nhanes_analytic.py. They pass
hormone values through untouched: nothing here summarises an outcome.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

import numpy as np
import pandas as pd

# Mixture A (urinary, pooled 2013-16), plan §5. Σ DEHP is derived.
URINARY = {
    "URXBP3": "BP-3",
    "URXBPH": "BPA",
    "URXBPS": "BPS",
    "URXBPF": "BPF",
    "URXTRS": "TCS",
    "URXMPB": "MeP",
    "URXEPB": "EtP",
    "URXPPB": "PrP",
    "URXBUP": "BuP",
    "URX14D": "2,5-DCP",
    "URXDCB": "2,4-DCP",
    "URXMEP": "MEP",
    "URXMBP": "MnBP",
    "URXMIB": "MiBP",
    "URXMZP": "MBzP",
    "URXMC1": "MCPP",
    "URXCNP": "MCNP",
    "URXCOP": "MCOP",
}
DEHP_METABOLITES = {"URXMHP": "MEHP", "URXMHH": "MEHHP", "URXMOH": "MEOHP", "URXECP": "MECPP"}
# Mixture B (serum, 2015-16), plan §5. PFOA and PFOS are isomer sums (C8).
SERUM_SINGLE = {"LBXPFHS": "PFHxS", "LBXPFNA": "PFNA", "LBXPFDE": "PFDA", "LBXPFUA": "PFUnDA"}
PFOA_ISOMERS = ("LBXNFOA", "LBXBFOA")
PFOS_ISOMERS = ("LBXNFOS", "LBXMFOS")
SSPFAS_PFOA = ("SSNPFOA", "SSBPFOA")
SSPFAS_PFOS = ("SSNPFOS", "SSMPFOS")


def lod_flag_column(value_col: str) -> str:
    """NHANES comment-code column for a result column (1 = below LOD)."""
    if value_col.startswith("URX"):
        return "URD" + value_col[3:] + "LC"
    if value_col.startswith("LBX"):
        return "LBD" + value_col[3:] + "L"
    if value_col.startswith("SS"):
        return "SD" + value_col[2:] + "L"
    raise ValueError(value_col)


def detected(df: pd.DataFrame, value_col: str) -> pd.Series:
    """True when measured at or above the LOD, False below it, NA when not measured."""
    flag = df.get(lod_flag_column(value_col))
    if flag is None:  # some comment columns end in LC instead of L
        alt = lod_flag_column(value_col) + "C" if value_col.startswith("LBX") else None
        flag = df.get(alt) if alt else None
    if flag is None:
        raise KeyError(f"no LOD comment column for {value_col}")
    out = pd.Series(pd.NA, index=df.index, dtype="boolean")
    measured = df[value_col].notna()
    out[measured] = flag[measured] == 0
    return out


def molar_sum(df: pd.DataFrame, columns: dict[str, float]) -> tuple[pd.Series, pd.Series]:
    """Σ (ng/mL ÷ g/mol) = µmol/L across `columns` {value_col: molar mass}. Missing if any
    component is missing. Detected when any component is detected (C8)."""
    parts = [df[c] / mm for c, mm in columns.items()]
    total = pd.concat(parts, axis=1).sum(axis=1, min_count=len(parts))
    total[pd.concat(parts, axis=1).isna().any(axis=1)] = np.nan
    det = pd.concat([detected(df, c) for c in columns], axis=1).any(axis=1, skipna=False)
    return total, det.astype("boolean").mask(total.isna())


def isomer_sum(df: pd.DataFrame, cols: Iterable[str]) -> tuple[pd.Series, pd.Series]:
    cols = list(cols)
    total = df[cols].sum(axis=1, min_count=len(cols))
    det = pd.concat([detected(df, c) for c in cols], axis=1).any(axis=1, skipna=False)
    return total, det.astype("boolean").mask(total.isna())


def menopausal_status(
    rhq031: pd.Series, rhd043: pd.Series, rhq305: pd.Series, age: pd.Series
) -> pd.Series:
    """Plan §3 for women:
    pre  = regular periods in the past 12 months (RHQ031 = 1) and not both ovaries removed;
    post = no periods (RHQ031 = 2) because of hysterectomy (3) or menopause (7), or both
           ovaries removed (RHQ305 = 1), or age >= 55 with status otherwise unknown;
    unknown = anything else, including no periods because of hysterectomy with ovaries not
           both removed under age 55 (their status can't be told; sensitivity S6 moves them,
           see `hysterectomy_ovaries_kept`)."""
    ovaries_out = rhq305 == 1
    pre = (rhq031 == 1) & ~ovaries_out
    hyst_kept = hysterectomy_ovaries_kept(rhq031, rhd043, rhq305, age)
    post = ((rhq031 == 2) & rhd043.isin([3, 7]) & ~hyst_kept) | ovaries_out
    status = pd.Series("unknown", index=rhq031.index, dtype="object")
    status[pre] = "pre"
    status[post] = "post"
    status[(status == "unknown") & (age >= 55)] = "post"
    return status


def hysterectomy_ovaries_kept(
    rhq031: pd.Series, rhd043: pd.Series, rhq305: pd.Series, age: pd.Series
) -> pd.Series:
    """Women under 55 without periods because of hysterectomy, ovaries not both removed:
    their true menopausal status is unknown. Plan §3 calls them unknown and S6 moves them."""
    return (rhq031 == 2) & (rhd043 == 3) & (rhq305 != 1) & (age < 55)


def drug_matches(rxddrug: pd.Series, generic_names: Iterable[str]) -> pd.Series:
    """True where any ';'-separated component of RXDDRUG equals, or starts with as a whole
    word, one of `generic_names` (C7). Case-insensitive."""
    names = sorted({n.strip().lower() for n in generic_names}, key=len, reverse=True)
    pattern = re.compile(r"^(?:" + "|".join(re.escape(n) for n in names) + r")\b")

    def hit(value: object) -> bool:
        if not isinstance(value, str):
            return False
        return any(pattern.match(part.strip().lower()) for part in value.split(";"))

    return rxddrug.map(hit).astype(bool)
