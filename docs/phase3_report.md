# Phase 3: entity resolution

**Status:** complete. Matcher tuned on dev, frozen, and evaluated once on the test split.
The test labels are Claude's drafts, accepted without human review (deviation 6), so the
evaluation is not independent.
**Date:** 2026-09-22.
**Evidence:** [`gold/sampling_manifest.json`](../gold/sampling_manifest.json),
[`gold/dev_labels_verification.json`](../gold/dev_labels_verification.json),
[`gold/test_labels_verification.json`](../gold/test_labels_verification.json),
[`evidence/resolution_tuning_grid.csv`](evidence/resolution_tuning_grid.csv),
[`evidence/resolution_dev.json`](evidence/resolution_dev.json),
[`config/resolution.frozen.json`](../config/resolution.frozen.json), deviations and
confirmations in [analysis_plan_deviations.md](analysis_plan_deviations.md).

The dev figures below are **tuning results**, not the evaluation. They're on labels you
accepted in bulk (deviation 5) and on the same strings the thresholds were chosen for, so they
are optimistic. The reported result will be the single run on the test split.

## What was built

1. **Parser and normaliser** (`resolution/parse.py`, 22 tests). Handles:
   - OCR hyphenation ("Alco - hol"), headers and batch codes, dash- and full-stop-separated
     lists, and locant commas ("1,2-hexanediol").
   - Items inside may-contain brackets, trailing sentences, and OCR-garbled Colour Index
     numbers.
2. **Mentions and strings.** A Dagster asset turns every product's list into mentions, and dbt
   builds `int_ingredient_strings` (distinct strings, product counts, frequency strata).
3. **Gold set** (seed 20260921): 500 strings, 200 dev plus 300 test. The test split is sealed
   in `gold/test_strings.sealed.csv` and has not been opened.
4. **Draft dev labels.** I labelled each string from chemistry knowledge first, then
   `verify_gold_drafts.py` checked every draft against CosIng and fetched DTXSIDs from PubChem
   (never typed from memory).
5. **Review page**, where you confirm or correct each draft. Decisions save to the page's own
   store; `merge_gold_reviews.py` writes them back to `gold/dev_labels.csv`, keeping the draft
   next to every correction.
6. **Matcher** (`resolution/`, 20 tests). Stages run in order: exact, synonym, fuzzy,
   embedding.
   - **Exact:** INCI names and CAS numbers.
   - **Synonym:** CosIng's alternative names, a curated general-purpose multilingual table,
     and PubChem synonyms.
   - **Fuzzy:** rapidfuzz, abstaining when two entities score about the same.
   - **Embedding:** multilingual sentence-transformer (paraphrase-multilingual-MiniLM-L12-v2,
     Apache-2.0). Dictionary vectors are cached on disk under a key of (model, names). It
     is an optional `embedding` extra (`make embedding`; CPU-only PyTorch in CI).
   - Each stage abstains rather than guess. Entity classes come from rules on the INCI name.
7. **Evaluation** (`resolution/evaluate.py`), implementing clarifications C3–C4: stage
   precision, cumulative recall, abstention, false-positive rate on non-resolvable strings,
   and class accuracy. Reported per stratum, unweighted, and mention-weighted
   (inverse-probability weights), with stratified bootstrap CIs.
8. **Protocol guards.**
   - `freeze_matcher.py` hashes the matcher code and tuned config.
   - `run_resolution.py test` refuses to run until the matcher is frozen, or if anything
     frozen has changed.
   - `check_parser_freeze.py` confirms the parser still reproduces the sampled population.
9. **Population resolution.** A Dagster asset plus `int_ingredient_resolution`, smoke-tested
   offline on all 61,211 strings. The real run waits for the frozen matcher.

## What we found

- **Population:** 20,610 products with ingredient text give 332,120 mentions and 61,211
  distinct strings.
  - **Head:** 620 strings (top 1%) carry 223,220 mentions (67%).
  - **Tail:** 51,685 strings appear once. Much of it is marketing text, addresses and OCR
    debris.
- **Dev labelling exposed parser defects,** e.g. "1,2-hexanediol" split into "2-hexanediol"
  (a head string). I fixed the parser (1.1.0), archived the first sample unopened, and
  resampled with the same seed. The 24 strings I had already seen were kept out of the new test
  split. This is deviation 4.
- **Refactor check:** the later lint and typing clean-up of the parser changes nothing. All
  332,120 mentions come out identical; the parser is now frozen on this output hash.
- **Draft dev labels by class:** 57 defined chemicals, 48 polymer/UVCB, 39 botanical extracts,
  30 non-chemical, 20 unresolvable, 6 undisclosed mixtures.
  - 139 are resolvable (CosIng INCI and/or DTXSID).
  - 18 are flagged for your attention, mostly where PubChem's name route and the CosIng-CAS
    route disagree on the DTXSID (e.g. carvone: racemic vs one enantiomer).
- **Lessons from building the matcher:**
  - CosIng lists some substances under several INCI names (AQUA and WATER; CI 77891 and
    TITANIUM DIOXIDE), so scoring compares DTXSIDs as well as INCI names.
  - PubChem returns HTTP 500 for garbled names, so only plausible chemical names are sent to it.
  - Sending PubChem every leftover string would take about 7 hours. The PubChem route is
    therefore limited to strings used by at least 2 products. The rule applies identically to
    gold and population strings, and its cost to tail recall will show in the evaluation.

## Tuning on dev (rule C6, fixed before tuning)

- **Grid:** 864 configurations, each run through the real stage functions. The winner was
  re-run through `run_resolution.py dev` and reproduced exactly (F1 0.922509).
- **Chosen:** fuzzy score ≥ 85 with margin 2; embedding cosine ≥ 0.90 with margin 0.02;
  **PubChem route off**.
- **Dev results** (unweighted, 95% bootstrap CIs):
  - Overall precision 0.947 [0.906, 0.984], recall 0.899 [0.850, 0.942].
  - Abstention 0.340; false positives on non-resolvable strings 0.082.
  - Class accuracy of predictions 0.902.

| Stage | Dev predictions | Precision [95% CI] | Cumulative recall |
|---|---|---|---|
| exact | 101 | 0.970 [0.932, 1.000] | 0.705 |
| synonym | 6 | 1.000 | 0.748 |
| fuzzy | 21 | 0.857 [0.688, 1.000] | 0.878 |
| embedding | 4 | 0.750 [0.035, 1.000] | 0.899 |

- **PubChem route:** it added 2 synonym matches on dev and both were wrong (synonym precision
  0.75), so no configuration with it on passed C6. It also didn't raise F1 (0.915 vs 0.923).
  Dropping it saves about 7 hours of lookups on the full population.
- **Embedding stage:** its dev precision (0.75) is below the 0.80 floor. C6 applies the floor
  only to stages with at least 5 predictions, and it made 4, so it stays on as the rule
  dictates. The CI is very wide (0.035 to 1.000); the test split will show whether it earns
  its place.
- **Frozen** 2026-09-22 12:08 UTC; hashes of 9 files are in `config/resolution.frozen.json`.

## Deviations logged this phase

| # | What | Why |
|---|---|---|
| 2 | Label classes: `defined_chemical` replaces the bare "dtxsid" class; a DTXSID may accompany any class | Registered wording mixed an identifier with a category |
| 3 | Test labels drafted after the matcher is frozen | The drafter also builds the matcher |
| 4 | Parser 1.1.0 and resample | Dev labelling exposed parser defects |
| 5 | Dev labels accepted in bulk, not reviewed row by row | Owner's instruction; dev labels are effectively Claude's |
| 6 | Test labels accepted as drafted, no human review | Owner's instruction; evaluation not independent |

Clarifications C1–C5 (population, label schema, correctness rule, metrics, labelling method)
were fixed before sampling; C6 (tuning rule) before tuning.

## Final evaluation (test split, run once)

> **Read with deviation 6 in mind.** The 300 test labels were drafted by Claude, who also
> built the matcher, and were accepted without human review. These figures measure agreement
> with the builder's own labels, so treat them as leaning optimistic.

- 300 test strings, of which 212 are resolvable.
- Source: [`evidence/resolution_test.json`](evidence/resolution_test.json), with row-level
  output in `resolution_test_rows.csv`.

| Stage | Predictions | Precision [95% CI] | Cumulative recall [95% CI] |
|---|---|---|---|
| exact | 165 | 0.970 [0.940, 0.994] | 0.755 [0.704, 0.806] |
| synonym | 4 | 0.750 [0.000, 1.000] | 0.769 [0.720, 0.820] |
| fuzzy | 31 | 0.742 [0.581, 0.889] | 0.877 [0.834, 0.917] |
| embedding | 10 | **0.400 [0.100, 0.750]** | 0.896 [0.857, 0.934] |

| | Precision [95% CI] | Recall [95% CI] |
|---|---|---|
| Overall, unweighted | 0.905 [0.864, 0.941] | 0.896 [0.857, 0.934] |
| Overall, **mention-weighted** | 0.965 [0.940, 0.981] | 0.961 [0.935, 0.979] |
| Head (≥56 products) | 0.989 [0.966, 1.000] | 0.989 [0.966, 1.000] |
| Torso (2–55) | 0.909 [0.848, 0.965] | 0.920 [0.860, 0.968] |
| Tail (1 product) | 0.676 [0.514, 0.829] | 0.622 [0.456, 0.767] |

- Unweighted: abstention 0.300; false positives on non-resolvable strings 0.148 [0.075,
  0.232]; class accuracy of predictions 0.829 [0.775, 0.877].
- Mention-weighted: abstention 0.130; false positives on non-resolvable 0.147.

**What this says**
- **Per mention, the matcher is good.** About 96% precision and 96% recall weighted by how often
  strings occur, because the common strings are clean and resolve exactly. Most ingredient
  mentions in products are identified correctly.
- **The tail is where it breaks:** 0.68 precision on one-off strings, which are OCR debris,
  typos and glued text.
- **The embedding stage fails on test:** 4 of 10 correct (0.40). On dev it was 3 of 4, and the
  pre-registered rule kept it because it made fewer than 5 dev predictions. That exemption was
  too lenient. On test it adds recall (0.877 → 0.896) at a clear cost in precision.
- **Fuzzy (0.74) and synonym (0.75, only 4 predictions)** also do worse than on dev, as
  expected for thresholds tuned on the dev strings.
- **Dev → test drop:** overall precision fell from 0.947 to 0.905. That's the size of the
  optimism in the dev figure.

**Consequence for Phase 4.** The evaluated system is the frozen one, embedding stage
included. Changing the matcher now, for example by dropping the embedding stage, would create
a version with no untouched test set left to evaluate it. The honest options are:
- keep the frozen matcher and **flag every embedding- and fuzzy-stage match as low confidence**
  in the product profiles; or
- change it and label the new version as **not independently evaluated**.

That decision comes at the start of Phase 4.

## Test labels (drafted after the freeze)

- 300 drafts: 89 defined chemicals, 66 botanical extracts, 64 polymer/UVCB, 44 non-chemical,
  26 unresolvable, 11 undisclosed mixtures.
- 212 are resolvable. 14 are flagged, mostly where the name route and the CosIng-CAS route
  give different DTXSIDs.

## Next (Phase 4)

1. Decide how embedding- and fuzzy-stage matches are treated (see above).
2. Resolve the full population with the frozen matcher.
3. Build chemical identity, bioactivity marts, the product endocrine-activity profile and the
   explorer.
