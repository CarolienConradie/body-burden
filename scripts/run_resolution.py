"""Run the matcher on a gold split and score it.

    # development (dev split):
    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/run_resolution.py dev
    # the one final evaluation, only after the matcher is frozen (deviation 3):
    BODY_BURDEN_DATA=$PWD/data .venv/bin/python scripts/run_resolution.py test

Scoring uses only rows whose status is `confirmed`, `corrected` or `bulk_accepted`
(deviation 5: owner-accepted drafts, not individually reviewed; reported as such).
Unreviewed drafts are not gold (clarification C5). `--provisional` scores against drafts
too, for debugging only; its output is labelled as such and never reported as a result.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path

import duckdb
import pandas as pd

from body_burden.ingest.pubchem import PubChem
from body_burden.resolution import dictionary, embedding, evaluate, identity, matchers
from body_burden.settings import DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "gold"
EVIDENCE = ROOT / "docs" / "evidence"


def load_config() -> matchers.MatcherConfig:
    path = ROOT / "config" / "resolution.json"
    return (
        matchers.MatcherConfig(**json.loads(path.read_text()))
        if path.exists()
        else matchers.MatcherConfig()
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=["dev", "test"])
    ap.add_argument("--provisional", action="store_true")
    args = ap.parse_args()
    if args.split == "test":
        if not (ROOT / "config" / "resolution.frozen.json").exists():
            raise SystemExit("the test split is sealed until the matcher is frozen (deviation 3)")
        import freeze_matcher  # same folder

        freeze_matcher.verify()

    labels = pd.read_csv(GOLD / f"{args.split}_labels.csv")
    strings = pd.read_csv(
        GOLD / ("test_strings.sealed.csv" if args.split == "test" else "dev_strings.csv")
    )[["gold_id", "n_mentions", "n_products"]]
    gold = labels.merge(strings, on="gold_id")
    if not args.provisional:
        gold = gold[gold["status"].isin(["confirmed", "corrected", "bulk_accepted"])]
        if gold.empty:
            raise SystemExit("no reviewed labels yet; use --provisional to debug against drafts")

    con = duckdb.connect(str(ROOT / "data" / "warehouse.duckdb"), read_only=True)
    cosing = con.execute(
        "select substance_id, inci_name, inci_usa_name, inn_name, ph_eur_name, chemical_name, "
        "casrn_list from staging.stg_cosing_ingredients"
    ).fetchdf()
    d = dictionary.build(cosing, ROOT / "config" / "resolution_synonyms.yaml")
    cfg = load_config()
    pc = PubChem()
    stage4 = embedding.build_stage(d, cfg, DATA_DIR / "cache" / "embeddings")
    if cfg.embedding_enabled and stage4 is None:
        raise SystemExit("embedding stage enabled but sentence-transformers is not installed")
    preds = matchers.resolve(
        d,
        gold["normalised_text"].tolist(),
        cfg,
        pc,
        n_products=gold["n_products"].astype(int).tolist(),
        embedding=stage4,
    )
    preds = identity.attach_dtxsids(d, preds, pc)
    pred_df = pd.DataFrame([dataclasses.asdict(p) for p in preds])
    scored = evaluate.score_rows(gold, pred_df)

    manifest = json.loads((GOLD / "sampling_manifest.json").read_text())
    report = evaluate.evaluate(scored, manifest["population"])
    report["split"] = args.split
    report["provisional_against_unreviewed_drafts"] = args.provisional
    report["label_status_counts"] = gold["status"].value_counts().to_dict()
    report["config"] = dataclasses.asdict(cfg)
    tag = f"{args.split}{'_provisional' if args.provisional else ''}"
    (EVIDENCE / f"resolution_{tag}.json").write_text(json.dumps(report, indent=2))
    scored.to_csv(EVIDENCE / f"resolution_{tag}_rows.csv", index=False)

    ow = report["overall_unweighted"]
    for k in [
        "exact_precision",
        "synonym_precision",
        "fuzzy_precision",
        "embedding_precision",
        "exact_cumulative_recall",
        "synonym_cumulative_recall",
        "fuzzy_cumulative_recall",
        "overall_precision",
        "overall_recall",
        "abstention_rate",
        "false_positive_on_unresolvable",
        "class_accuracy_of_predictions",
    ]:
        e, (lo, hi) = ow[k]["estimate"], ow[k]["ci95"]
        print(f"{k:34s} {e:6.3f}  [{lo:.3f}, {hi:.3f}]")
    if args.provisional:
        print("PROVISIONAL: scored against unreviewed drafts. Debugging only; not a result.")


if __name__ == "__main__":
    main()
