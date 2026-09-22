"""Freeze the matcher before the test labels are drafted (deviation 3).

Records the SHA-256 of every file that determines the matcher's behaviour, plus the tuned
config, in config/resolution.frozen.json. After this, `run_resolution.py test` is allowed
to run, and it refuses to if any frozen file has changed.

    .venv/bin/python scripts/freeze_matcher.py
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "config" / "resolution.frozen.json"
FILES = [
    "src/body_burden/resolution/parse.py",
    "src/body_burden/resolution/dictionary.py",
    "src/body_burden/resolution/matchers.py",
    "src/body_burden/resolution/embedding.py",
    "src/body_burden/resolution/identity.py",
    "src/body_burden/resolution/evaluate.py",
    "src/body_burden/ingest/pubchem.py",
    "config/resolution_synonyms.yaml",
    "config/resolution.json",
]


def digest(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def main() -> None:
    if FROZEN.exists():
        raise SystemExit("matcher already frozen; unfreezing needs a logged deviation")
    missing = [f for f in FILES if not (ROOT / f).exists()]
    if missing:
        raise SystemExit(f"cannot freeze, missing: {missing} (tune on dev first)")
    record = {
        "frozen_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "files": {f: digest(f) for f in FILES},
        "config": json.loads((ROOT / "config" / "resolution.json").read_text()),
    }
    FROZEN.write_text(json.dumps(record, indent=2))
    print(json.dumps(record, indent=2))


def verify() -> None:
    record = json.loads(FROZEN.read_text())
    changed = [f for f, h in record["files"].items() if digest(f) != h]
    if changed:
        raise SystemExit(f"frozen matcher files changed since freezing: {changed}")


if __name__ == "__main__":
    main()
