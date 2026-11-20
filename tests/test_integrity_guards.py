"""The research-integrity guards, checked on every push rather than only when someone runs them.

Each of these records a state that must not change after a fixed point: the analysis plan once
registered, the gold strings once sampled, the matcher once frozen for its single evaluation.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts import freeze_matcher

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_analysis_plan_matches_its_registered_hash() -> None:
    expected = (ROOT / "docs" / "analysis_plan.sha256").read_text().split()[0]
    assert sha256(ROOT / "docs" / "analysis_plan.md") == expected


def test_gold_strings_match_the_hashes_recorded_when_they_were_sampled() -> None:
    manifest = json.loads((ROOT / "gold" / "sampling_manifest.json").read_text())
    for name, expected in manifest["files"].items():
        assert sha256(ROOT / "gold" / name) == expected, f"gold/{name} changed after sampling"


def test_frozen_matcher_files_are_unchanged() -> None:
    # Raises SystemExit naming any file that differs from config/resolution.frozen.json.
    freeze_matcher.verify()
