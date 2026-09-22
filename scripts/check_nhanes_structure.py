"""Structural check promised in docs/analysis_plan.md §8.

Do the environmental lab files of a cycle share one subsample (same participants, same
weights)? Reads SEQN, weights, age and whether a value is present. It never computes a
distribution or association of exposure or hormone values, so the pre-registration
stays blind.

    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/check_nhanes_structure.py
"""

from __future__ import annotations

import datetime as dt
import json
from itertools import combinations
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "evidence" / "nhanes_structure.json"

GROUPS: dict[str, dict[str, Any]] = {
    "H": {"weight": "WTSB2YR", "files": ["ephpp", "phthte", "pfas"]},
    "I": {"weight": "WTSB2YR", "files": ["ephpp", "phthte", "pfas"]},
    "G": {"weight": "WTSA2YR", "files": ["eph", "pp", "phthte", "pfc", "thyrod"]},
}


def seqn_weights(
    con: duckdb.DuckDBPyConnection, file: str, cycle: str, weight: str
) -> dict[int, float | None]:
    rows = con.execute(
        f'select SEQN, "{weight}" from staging.stg_nhanes__{file} where cycle = ?', [cycle]
    ).fetchall()
    return {int(s): (None if w is None else float(w)) for s, w in rows}


def main() -> None:
    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    report: dict[str, Any] = {"run_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}
    for cycle, spec in GROUPS.items():
        w = spec["weight"]
        data = {f: seqn_weights(con, f, cycle, w) for f in spec["files"]}
        cyc: dict[str, Any] = {"weight": w, "files": {}}
        for f, d in data.items():
            cyc["files"][f] = {
                "n_rows": len(d),
                "n_positive_weight": sum(1 for v in d.values() if v and v > 0),
            }
        ages = dict(
            con.execute(
                "select SEQN, RIDAGEYR from staging.stg_nhanes__demo where cycle = ?", [cycle]
            ).fetchall()
        )
        for f, d in data.items():
            file_ages = [ages[s] for s in d]
            cyc["files"][f]["age_range"] = [min(file_ages), max(file_ages)]
        pairs = {}
        for a, b in combinations(spec["files"], 2):
            shared = data[a].keys() & data[b].keys()
            same_w = sum(1 for s in shared if data[a][s] == data[b][s])
            pair: dict[str, Any] = {"shared": len(shared), "shared_with_identical_weight": same_w}
            for x, y in ((a, b), (b, a)):
                only = data[x].keys() - data[y].keys()
                only_ages = [ages[s] for s in only]
                pair["only_in_" + x] = len(only)
                pair["only_in_" + x + "_age_range"] = (
                    [min(only_ages), max(only_ages)] if only_ages else None
                )
            pairs[f"{a}~{b}"] = pair
        cyc["pairs"] = pairs
        # One subsample = weights agree for every shared participant and, in each pair,
        # one file's participants are a subset of the other's (files differ only by the
        # age range each lab measured).
        cyc["one_subsample"] = all(
            p["shared"] == p["shared_with_identical_weight"]
            and (p[f"only_in_{a}"] == 0 or p[f"only_in_{b}"] == 0)
            for (a, b), p in zip(combinations(spec["files"], 2), pairs.values(), strict=True)
        )
        report[cycle] = cyc

    # 2013-14 PFOA/PFOS isomers: are surplus-serum participants a subset of PFAS_H?
    ss = {
        int(r[0])
        for r in con.execute(
            "select SEQN from staging.stg_nhanes__sspfas where cycle = 'H'"
        ).fetchall()
    }
    pf = {
        int(r[0])
        for r in con.execute(
            "select SEQN from staging.stg_nhanes__pfas where cycle = 'H'"
        ).fetchall()
    }
    report["SSPFAS_H_vs_PFAS_H"] = {
        "sspfas_n": len(ss),
        "in_pfas_h": len(ss & pf),
        "not_in_pfas_h": len(ss - pf),
    }

    # Planned analytic sample size before exclusions: adults 20+ in subsample B with at
    # least one sex-steroid value present. Presence only; no values are summarised.
    report["adults_20plus_subsampleB_with_any_hormone"] = {
        cycle: con.execute(
            """
            select count(*) from staging.stg_nhanes__ephpp e
            join staging.stg_nhanes__demo d using (cycle, SEQN)
            join staging.stg_nhanes__tst t using (cycle, SEQN)
            where e.cycle = ? and e.WTSB2YR > 0 and d.RIDAGEYR >= 20
              and (t.LBXTST is not null or t.LBXEST is not null or t.LBXSHBG is not null)
            """,
            [cycle],
        ).fetchone()[0]  # type: ignore[index]
        for cycle in ("H", "I")
    }
    OUT.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
