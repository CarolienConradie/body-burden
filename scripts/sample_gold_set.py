"""Sample the entity-resolution gold set (analysis plan §12, clarifications C1-C5).

500 distinct normalised strings: 150 head, 200 torso, 150 tail, seed 20260921. Split
within each stratum: 200 dev (60/80/60) and 300 test (90/120/90).

The test strings go to gold/test_strings.sealed.csv. They are not opened until the matcher
is frozen (deviation 3). The manifest records each file's SHA-256, so any later change to
the sample is detectable.

`--resample-after-parser-fix` (deviation 4) archives the current sample unopened, draws a
new one from the current parser's population with the same seed, and moves any string
already seen during dev labelling out of the test split (swapped with an unseen dev
string from the same stratum).

    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/sample_gold_set.py
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "gold"
SEED = 20260921
PLAN = {"head": (150, 60), "torso": (200, 80), "tail": (150, 60)}  # (sampled, of which dev)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archive_previous_sample() -> tuple[set[str], str]:
    """Move the current sample to gold/discarded/parser-<version>/ and return the dev strings
    that were viewed during labelling, re-normalised with the current parser."""
    from body_burden.resolution.parse import normalise

    old = json.loads((GOLD / "sampling_manifest.json").read_text())
    dest = GOLD / "discarded" / f"parser-{old['parser_version']}"
    dest.mkdir(parents=True, exist_ok=False)
    for name in ("dev_strings.csv", "test_strings.sealed.csv", "sampling_manifest.json"):
        shutil.move(GOLD / name, dest / name)
    viewed = pd.read_csv(dest / "dev_strings.csv")["normalised_text"].map(normalise)
    return set(viewed), str(dest.relative_to(ROOT))


def main() -> None:
    GOLD.mkdir(exist_ok=True)
    resample = "--resample-after-parser-fix" in sys.argv
    viewed: set[str] = set()
    archived = None
    if (GOLD / "sampling_manifest.json").exists():
        if not resample:
            raise SystemExit("gold set already sampled; resampling would break the protocol")
        viewed, archived = archive_previous_sample()
    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    strings = con.execute(
        "select normalised_text, frequency_stratum, n_products, n_mentions, parser_version "
        "from intermediate.int_ingredient_strings order by normalised_text"
    ).fetchdf()
    rng = np.random.default_rng(SEED)
    picked = []
    swaps: dict[str, int] = {}
    for stratum, (n, n_dev) in PLAN.items():
        pool = strings[strings["frequency_stratum"] == stratum].reset_index(drop=True)
        idx = rng.choice(len(pool), size=n, replace=False)
        sample = pool.iloc[idx].copy().reset_index(drop=True)
        split = ["dev"] * n_dev + ["test"] * (n - n_dev)
        # Seen strings must not be in test: swap each with an unseen dev string.
        seen_test = [i for i in range(n_dev, n) if sample.loc[i, "normalised_text"] in viewed]
        unseen_dev = [i for i in range(n_dev) if sample.loc[i, "normalised_text"] not in viewed]
        if len(seen_test) > len(unseen_dev):
            raise SystemExit(f"{stratum}: too many seen strings to keep them out of test")
        for t_i, d_i in zip(seen_test, rng.permutation(unseen_dev)[: len(seen_test)], strict=False):
            split[t_i], split[d_i] = "dev", "test"
        swaps[stratum] = len(seen_test)
        sample["split"] = split
        picked.append(sample.sort_values("split", kind="stable"))
    gold = pd.concat(picked, ignore_index=True)

    # Labelling context: one product that uses the string, with its raw text and a slice
    # of the full list around the mention.
    con.register("gold_strings", gold[["normalised_text"]])
    ctx = con.execute(
        """
        with m as (
            select m.normalised_text, m.raw_text, m.position, p.product_id, p.product_name,
                   p.ingredients_text,
                   row_number() over (partition by m.normalised_text order by p.product_id) rn
            from staging.stg_ingredient_mentions m
            join gold_strings g using (normalised_text)
            join staging.stg_products p using (product_id)
        )
        select normalised_text, raw_text as example_raw_text, product_id as example_product_id,
               product_name as example_product_name,
               left(ingredients_text, 400) as example_list_start
        from m where rn = 1
        """
    ).fetchdf()
    gold = gold.merge(ctx, on="normalised_text", how="left")
    gold.insert(0, "gold_id", [f"G{i:03d}" for i in range(1, len(gold) + 1)])
    cols = [
        "gold_id",
        "split",
        "frequency_stratum",
        "normalised_text",
        "n_products",
        "n_mentions",
        "example_raw_text",
        "example_product_id",
        "example_product_name",
        "example_list_start",
        "parser_version",
    ]
    gold = gold[cols]

    dev_path, test_path = GOLD / "dev_strings.csv", GOLD / "test_strings.sealed.csv"
    gold[gold["split"] == "dev"].to_csv(dev_path, index=False)
    gold[gold["split"] == "test"].to_csv(test_path, index=False)

    population = (
        strings.groupby("frequency_stratum")
        .agg(strings=("normalised_text", "size"), mentions=("n_mentions", "sum"))
        .to_dict("index")
    )
    manifest = {
        "sampled_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "seed": SEED,
        "plan": {k: {"sampled": v[0], "dev": v[1], "test": v[0] - v[1]} for k, v in PLAN.items()},
        "population": {k: {kk: int(vv) for kk, vv in v.items()} for k, v in population.items()},
        "parser_version": str(strings["parser_version"].iloc[0]),
        "parser_sha256": sha256(ROOT / "src" / "body_burden" / "resolution" / "parse.py"),
        "files": {p.name: sha256(p) for p in (dev_path, test_path)},
        "resampled_after_parser_fix": resample,
        "archived_previous_sample": archived,
        "previously_viewed_strings": len(viewed),
        "viewed_strings_moved_out_of_test": swaps,
        "viewed_strings_in_new_sample": int(gold["normalised_text"].isin(viewed).sum()),
        "viewed_strings_in_new_test": int(
            gold.loc[gold["split"] == "test", "normalised_text"].isin(viewed).sum()
        ),
    }
    (GOLD / "sampling_manifest.json").write_text(json.dumps(manifest, indent=2))
    # Report sizes only; never print test strings.
    print(json.dumps({k: v for k, v in manifest.items() if k != "files"}, indent=2))
    print(
        {
            "dev_rows": int((gold.split == "dev").sum()),
            "test_rows": int((gold.split == "test").sum()),
        }
    )


if __name__ == "__main__":
    main()
