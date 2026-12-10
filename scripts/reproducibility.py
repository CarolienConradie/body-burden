"""A receipt for every published number: what produced it, and whether it still does.

`make all` rebuilds the warehouse, but the numbers in the reports come from the R models, and
nothing checked that re-running them reproduces what is published. Two different things can go
wrong, and they need two different checks:

* **Drift on this machine.** A change to a model script silently moves an estimate. Caught by
  comparing SHA-256 hashes: the same code on the same data gives the same bytes, verified.
* **Drift across machines.** The published numbers came from macOS; CI rebuilds on Linux, where
  a different BLAS can move the last digits. Hashes would fail on that for no good reason, so
  there the check compares the numbers themselves, within a stated tolerance.

    python scripts/reproducibility.py write     record what the current artefacts hash to
    python scripts/reproducibility.py check     verify they still hash to that (same machine)
    python scripts/reproducibility.py compare A.json B.json [tol] [--fast-only]
                                                compare two evidence files
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "data" / "results"
EVIDENCE = ROOT / "docs" / "evidence"
MANIFEST = EVIDENCE / "reproducibility.json"

# Each artefact, the make target that builds it, and whether that target is in the fast half.
# "slow" artefacts take hours (M2 and M4), so they are recorded and verified on demand only --
# saying so here is the difference between a receipt and an overclaim.
ARTEFACTS: tuple[tuple[str, str, bool], ...] = (
    ("data/results/m1_single.csv", "make analysis", True),
    ("data/results/m3_qgcomp.csv", "make analysis", True),
    ("data/results/m3_qgcomp_weights.csv", "make analysis", True),
    ("data/results/sensitivity.csv", "make analysis", True),
    ("data/results/sensitivity_summary.csv", "make analysis", True),
    ("data/results/thyroid.csv", "make analysis", True),
    ("data/results/sunscreen_bp3.csv", "make analysis", True),
    ("data/results/mde.csv", "make analysis", True),
    ("data/results/validation.json", "make analysis", True),
    ("data/results/controls.json", "make analysis", True),
    ("data/results/m2_wqs.csv", "make analysis-slow", False),
    ("data/results/m2_wqs_weights.csv", "make analysis-slow", False),
    ("data/results/m4_bkmr.csv", "make analysis-slow", False),
    ("data/results/m4_bkmr_pips.csv", "make analysis-slow", False),
    ("data/results/m4_bkmr_overall.csv", "make analysis-slow", False),
    ("data/results/m4_bkmr_diagnostics.csv", "make analysis-slow", False),
    ("data/results/permutation_freedman-lane.csv", "make permute", False),
    ("data/results/permutation_summary.csv", "make permute", False),
    ("docs/evidence/phase5.json", "make phase5-evidence", True),
    ("docs/evidence/method_comparison.json", "make compare", True),
    ("docs/evidence/bkmr_convergence.json", "make bkmr-benchmark", True),
)
# generated_at moves on every run by design; it is not a published number.
VOLATILE = {"generated_at"}
# Sections of phase5.json built from the slow artefacts above. A rebuild that skips the slow
# models (CI does) cannot reproduce them, so `compare --fast-only` leaves them out on both sides
# instead of reporting their absence as drift. "incomplete" names whichever of them are missing.
SLOW_SECTIONS = frozenset({"m2_wqs", "m4_bkmr", "calibration", "incomplete"})


def without_slow_sections(payload: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in payload.items() if k not in SLOW_SECTIONS}


def strip_volatile(value: Any) -> Any:
    """Everything except the fields that move on every run whatever the numbers do."""
    if isinstance(value, dict):
        return {k: strip_volatile(v) for k, v in value.items() if k not in VOLATILE}
    if isinstance(value, list):
        return [strip_volatile(v) for v in value]
    return value


def sha256(path: Path) -> str:
    """The hash of what the file says, not of its bytes.

    Three of these artefacts stamp themselves with the time they were written, so a hash of
    their bytes changes on every run and would report drift that is not drift. For JSON the
    hash is taken over a canonical form with those fields removed; a CSV has no such field and
    is hashed as it stands.
    """
    if path.suffix == ".json":
        canonical = json.dumps(strip_volatile(json.loads(path.read_text())), sort_keys=True)
        return hashlib.sha256(canonical.encode()).hexdigest()
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def describe(path: Path) -> dict[str, Any]:
    text = path.read_text()
    return {
        "sha256": sha256(path),
        "hashed": "canonical JSON, without the timestamp" if path.suffix == ".json" else "bytes",
        "bytes": path.stat().st_size,
        "lines": text.count("\n"),
    }


def build_manifest() -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    missing: list[str] = []
    for relative, target, fast in ARTEFACTS:
        path = ROOT / relative
        if not path.exists():
            missing.append(relative)
            continue
        entries.append({"path": relative, "built_by": target, "fast": fast, **describe(path)})
    return {
        "note": (
            "SHA-256 of every artefact a published number is read from, and the command that"
            " builds it. `make verify` re-runs the fast half and checks both ways."
        ),
        "what_each_check_covers": {
            "hashes": (
                "Every value in every artefact, exactly. Only valid on the machine that wrote"
                " them: a rebuild on another platform can move the last digits for no reason"
                " worth failing over."
            ),
            "numbers": (
                "Only the values that reach docs/evidence/phase5.json, compared within a"
                " relative tolerance, so it works on any platform. That is most of what the"
                " reports quote but NOT every row of every result file: an estimate that no"
                " report mentions can move without this check noticing. The hashes are what"
                " cover those."
            ),
            "slow_models": (
                "M2 (WQS) and M4 (BKMR) take hours and the permutation calibration about half an"
                " hour, so `make verify` does not re-run them. Their hashes are recorded here and"
                " checked, which catches a file that changed on disk, but nothing here re-derives"
                " them. `make analysis-slow` and `make permute` do."
            ),
        },
        "artefacts": entries,
        "not_recorded": missing,
    }


def numeric_differences(
    published: Any, rebuilt: Any, tolerance: float, path: str = ""
) -> list[tuple[str, float, float]]:
    """Every number that moved by more than `tolerance`, relative, with where it was."""
    out: list[tuple[str, float, float]] = []
    if isinstance(published, dict) and isinstance(rebuilt, dict):
        for key in published.keys() | rebuilt.keys():
            if key in VOLATILE:
                continue
            here = f"{path}.{key}" if path else str(key)
            if key not in published or key not in rebuilt:
                out.append((f"{here} (present in only one)", math.nan, math.nan))
                continue
            out.extend(numeric_differences(published[key], rebuilt[key], tolerance, here))
    elif isinstance(published, list) and isinstance(rebuilt, list):
        if len(published) != len(rebuilt):
            out.append((f"{path} (length {len(published)} -> {len(rebuilt)})", math.nan, math.nan))
            return out
        for index, (a, b) in enumerate(zip(published, rebuilt, strict=True)):
            out.extend(numeric_differences(a, b, tolerance, f"{path}[{index}]"))
    elif isinstance(published, bool) or isinstance(rebuilt, bool):
        if published != rebuilt:
            out.append((path, float(published), float(rebuilt)))
    elif isinstance(published, int | float) and isinstance(rebuilt, int | float):
        scale = max(abs(float(published)), abs(float(rebuilt)), 1e-12)
        if abs(float(published) - float(rebuilt)) / scale > tolerance:
            out.append((path, float(published), float(rebuilt)))
    elif published != rebuilt:
        out.append((path, math.nan, math.nan))
    return out


def command_write() -> int:
    manifest = build_manifest()
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    recorded = len(manifest["artefacts"])
    fast = sum(1 for a in manifest["artefacts"] if a["fast"])
    print(f"wrote {MANIFEST.relative_to(ROOT)}: {recorded} artefacts ({fast} in the fast half)")
    for name in manifest["not_recorded"]:
        print(f"  not built here, so not recorded: {name}")
    return 0


def command_check() -> int:
    if not MANIFEST.exists():
        print("no manifest yet: run `python scripts/reproducibility.py write`")
        return 1
    manifest = json.loads(MANIFEST.read_text())
    drifted, checked, absent = [], 0, []
    for entry in manifest["artefacts"]:
        path = ROOT / entry["path"]
        if not path.exists():
            absent.append(entry)
            continue
        checked += 1
        actual = sha256(path)
        if actual != entry["sha256"]:
            drifted.append((entry["path"], entry["sha256"], actual))
    for name, expected, actual in drifted:
        print(f"DRIFTED  {name}\n    recorded {expected[:16]}…\n    now      {actual[:16]}…")
    for entry in absent:
        print(f"MISSING  {entry['path']} (build it with `{entry['built_by']}`)")
    print(f"\n{checked} artefacts checked, {len(drifted)} drifted, {len(absent)} missing")
    return 1 if drifted else 0


def command_compare(before: Path, after: Path, tolerance: float, fast_only: bool = False) -> int:
    """Compare two evidence files numerically, for a rebuild on another platform.

    With `fast_only`, the sections built from slow artefacts are left out of both files: a
    rebuild that did not run those models has nothing to compare them with.
    """
    published = json.loads(before.read_text())
    rebuilt = json.loads(after.read_text())
    if fast_only:
        published, rebuilt = without_slow_sections(published), without_slow_sections(rebuilt)
    differences = numeric_differences(published, rebuilt, tolerance)
    for where, was, now in differences[:40]:
        if math.isnan(was):
            print(f"CHANGED  {where}")
        else:
            print(f"MOVED    {where}: {was:.6g} -> {now:.6g}")
    if len(differences) > 40:
        print(f"... and {len(differences) - 40} more")
    print(
        f"\ncompared {before.name} against {after.name} at a relative tolerance of"
        f" {tolerance:g}: {len(differences)} differences"
    )
    return 1 if differences else 0


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    if command == "write":
        return command_write()
    if command == "check":
        return command_check()
    if command == "compare":
        args = [a for a in sys.argv[2:] if a != "--fast-only"]
        if len(args) < 2:
            print(
                "usage: reproducibility.py compare <before.json> <after.json> [tolerance]"
                " [--fast-only]"
            )
            return 2
        tolerance = float(args[2]) if len(args) > 2 else 1e-6
        return command_compare(
            Path(args[0]), Path(args[1]), tolerance, fast_only="--fast-only" in sys.argv[2:]
        )
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
