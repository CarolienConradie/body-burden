# Phase 2: pre-registration, ingestion and staging

**Status:** complete, awaiting review · **Date:** 2026-09-21
**Evidence:** [`evidence/nhanes_structure.json`](evidence/nhanes_structure.json),
[`evidence/phase2_quality.json`](evidence/phase2_quality.json). Every data figure below comes
from those two files. Build figures (test counts, timings) come from the run logs and the dbt
manifest.

> Research and education only, not medical advice. No associations between chemicals and
> hormones have been computed. That happens in Phase 5, under the registered plan.

## Decisions carried in from Phase 1

| # | Decision | How it was applied |
|---|---|---|
| 1 | CTX API key | Not needed yet. ToxCast v4.3 annotations and cytotoxicity come from the CC0 bulk files. Per-chemical CTX calls start in Phase 4 once `CTX_API_KEY` is set. **You still need to email `ccte_api@epa.gov`.** |
| 2 | Install R | Done: R 4.6.1 via Homebrew. The CRAN packages get installed in Phase 5. |
| 3 | Gold set | Protocol pre-registered (plan §12): 500 strings, 200 dev / 300 held-out test, drafted by Claude, confirmed by you. Built in Phase 3. |
| 4 | Open Food Facts | Left out of v1. |
| 5 | 2013–14 PFOA/PFOS | *My call, since I hadn't given a recommendation:* PFOA/PFOS use 2015–16 only in the primary analysis. The 2013–14 surplus-serum set is sensitivity analysis S8. |
| 6 | Thyroid | *My call:* included as a secondary, exploratory 2011–12 arm (plan Q4/H5). |
| 7 | CosIng API | Used, with snapshots and coverage checks. It needed more work than expected (see below). |

## What was built

1. **Pre-registered analysis plan**
   ([analysis_plan.md](analysis_plan.md)). Written and hashed (SHA-256 `7479a6c2…`) *before*
   any NHANES value was loaded. It covers questions, hypotheses, population, exclusions,
   menopausal-status rules, exposures, the detection-frequency rule, creatinine handling,
   covariates, survey design, the four model families, multiplicity, 10 sensitivity analyses,
   the sunscreen deep-dive and gold-set evaluation.
   - A pre-commit hook and CI both refuse any edit to the plan.
   - Changes go in [analysis_plan_deviations.md](analysis_plan_deviations.md): one deviation so
     far (moving the log itself out of the hashed file).
2. **Ingestion package** (`src/body_burden/`).
   - A polite HTTP client: retries with backoff, per-source pacing, atomic downloads.
   - One module per source.
   - **pandera contracts** checked before anything is written: SEQN unique and positive, weights
     ≥ 0, LOD comment codes ∈ {0, 1}, barcode present, CSCP dates parseable, CosIng documents
     unique.
3. **Dagster software-defined assets** (`defs.py`). 25 raw assets feed 26 dbt assets (25
   models + 1 seed).
   - Open*Facts and CosIng: daily snapshot partitions. Only today's can run, because upstream
     serves only the current dump, so a "backfill" would mislabel data.
   - NHANES: static partitions per cycle (G/H/I), one asset per file type.
   - CSCP and ToxCast: fixed releases.
   - A weekly schedule is defined.
4. **dbt project** (DuckDB).
   - 24 staging models, plus an **incremental** product-history model (a new row only when an
     ingredient list changes).
   - The NHANES biomarker → parent-chemical seed (49 variables).
   - CAS check-digit validation as a macro.
   - **125 data tests: 124 pass, 1 documented warning** (`dbt build`: PASS=150, which counts
     models and the seed too).
5. **Quality tooling.**
   - 31 pytest tests (contracts, CosIng coverage logic, file quirks, retries, Dagster wiring).
   - ruff, strict mypy, pre-commit.
   - Universal pinned lock file (470 lines).
   - Makefile: `make all` rebuilds everything from public raw data in about 6 minutes.
   - GitHub Actions: `ci.yml` (quality gate, plus full rebuild on main) and `refresh.yml`
     (weekly).
   - dbt docs site generated.

## What we found

### Upstream problems caught by the contracts (each would otherwise have corrupted data silently)
- **CosIng caps any query at 10,000 hits.** A naive page-through would have loaded under a third
  of the 33,654 ingredients without any error.
- **CosIng range filters are unreliable.** Unrelated `substanceId` ranges returned identical
  counts. The fix is disjoint buckets built from exact `terms` filters on ingredient function,
  which must add up exactly to the total.
- **The CosIng index holds duplicate documents:** 16 ingredient and 4 substance records.
  Staging collapses them to **33,638 ingredients and 2,385 substances**, and records how many
  were merged.
- **The CHHS download** redirects to a signed S3 URL that Python's urllib corrupts. httpx
  handles it correctly.
- **DuckDB 1.5 internal error** when filtering a Hive partition column through a subquery.
  Worked around with a window `qualify`.

### Products and chemicals (`phase2_quality.json`)
- Open Beauty Facts: 64,237 products, 17,626 with ingredient text. Open Products Facts: 41,133
  products, 2,984 with ingredient text. **No duplicate barcodes** in either dump.
- CSCP: rows whose CAS number is missing or fails the check digit or format keep a null
  `casrn`. The counts and examples stay in local builds only (`DATA_LICENSE.md`).
- CosIng:
  - **Only 14,854 of 33,638 ingredients (44%) carry any CAS number.** 1,199 carry several.
  - 39 of 16,334 CAS tokens fail the check digit.
  - So the matcher can't rely on CAS. INCI names and synonyms will do most of the work (Phase 3).
- ToxCast v4.3: 1,647 assay endpoints, 263 aimed at nuclear receptors, 71 mapped to ESR1, ESR2
  or AR. Cytotoxicity bounds for 10,487 chemicals.

### NHANES structure (`nhanes_structure.json`, no values examined)
- **Plan §8 confirmed.** In each cycle, the phenol, phthalate and PFAS files are one subsample
  with identical weights for every shared participant. They differ only by the ages each lab
  covered: urine from 6 (from 3 for 2015–16 phthalates), serum from 12. The same holds for the
  2011–12 thyroid arm.
- All 1,954 participants in the 2013–14 surplus PFOA/PFOS set are in PFAS_H.
- **Analytic sample before exclusions** (adults ≥ 20 in subsample B with any sex-steroid value):
  **1,785 in 2013–14 and 1,661 in 2015–16.** Splitting three ways (men, premenopausal and
  postmenopausal women) and applying exclusions will shrink each stratum, so estimates will be
  imprecise. The report will say so.
- One upstream oddity: one urine creatinine of exactly 0 in COTNAL_G. The analysis takes
  creatinine from other files, so it's documented as a warning rather than hidden.

## Not done yet (by design or blocked)
- **No git commit** has been made. The repo is initialised locally and every pre-commit hook
  passes. The workflows are untested until the repo is pushed to GitHub, which is your call.
- Dagster asset-graph screenshot: postponed to the deliverables phase (the browser pane was
  hidden during this session).
- Publishing marts to GitHub Releases: comes once marts exist (Phase 4).

## Proposed next phases
- **Phase 3:** entity resolution. Parse and normalise ingredient strings, then match in four
  stages (exact, synonym, fuzzy, embedding). Sample the gold set, have you confirm it, and report
  precision and recall per stage on the held-out 300.
- **Phase 4:** chemical identity (CosIng / PubChem / CTX → `dim_chemical`), bioactivity marts,
  the product endocrine-activity profile, the DuckDB-WASM explorer, and publishing.
- **Phase 5:** NHANES analysis under the registered plan (M1–M4, the sunscreen deep-dive, the
  thyroid arm).
- **Phase 6:** README, ethics, model card, data engineering decisions, screenshots.
