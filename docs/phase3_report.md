# Phase 3: entity resolution (in progress)

**Status:** paused, waiting on your review of the 200 dev labels. The embedding model is
installed (approved 2026-09-22). **Date:** 2026-09-22.
**Evidence:** [`gold/sampling_manifest.json`](../gold/sampling_manifest.json),
[`gold/dev_labels_verification.json`](../gold/dev_labels_verification.json), deviations and
confirmations in [analysis_plan_deviations.md](analysis_plan_deviations.md).

No matcher accuracy is reported yet. By protocol, figures come only from reviewed labels:
tuning on dev after your review, then one evaluation on the sealed test split after the
matcher is frozen.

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

## Deviations logged this phase

| # | What | Why |
|---|---|---|
| 2 | Label classes: `defined_chemical` replaces the bare "dtxsid" class; a DTXSID may accompany any class | Registered wording mixed an identifier with a category |
| 3 | Test labels drafted after the matcher is frozen | The drafter also builds the matcher |
| 4 | Parser 1.1.0 and resample | Dev labelling exposed parser defects |

Clarifications C1–C5 (population, label schema, correctness rule, metrics, labelling method)
were fixed before sampling.

## Next steps (once unblocked)

1. Merge your dev review.
2. Tune thresholds on dev: fuzzy score and margin, embedding cosine, and whether the PubChem
   route is worth its cost.
3. Write `config/resolution.json`, then freeze.
4. Draft the 300 test labels; you review them.
5. Run the one final evaluation and report precision and recall per stage with CIs, per
   stratum and mention-weighted.
6. Resolve the full population with the frozen matcher (the input to Phase 4).
