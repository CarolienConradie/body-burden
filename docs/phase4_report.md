# Phase 4: chemical identity, bioactivity evidence, product profiles, explorer

**Status:** built and tested. Hosting is decided (private repo, release assets); the missing
ToxCast pieces still need a free CTX API key. **Date:** 2026-09-22.
**Evidence:** [`evidence/phase4.json`](evidence/phase4.json), written by
`scripts/phase4_report.py`. Every figure below comes from it.

> **Hazard is not risk.** Everything here is evidence that a chemical *can* act on a hormone
> target at some concentration in cells or proteins in a dish. None of it says how much
> reaches a person from a product. There is no product score and no "toxic" label.
> Research and education only, not medical advice.

## What was built

1. **Population resolution.** The frozen Phase 3 matcher resolved all 61,211 ingredient
   strings. Every fuzzy- and embedding-stage match is flagged `low` confidence, because
   those stages were right 74% and 40% of the time on the held-out test.
2. **Bioactivity without an API key.** ToxCast v4.3's PubChem-format export (CC0, part of
   the release approved in Phase 1) supplies 3.33 million sample-level rows: hit call, AC50
   and BMD for 1,536 assay endpoints and 9,614 chemicals.
   - Loaded by a contracted Dagster asset.
   - Its outcome codes agree exactly with the hit calls, an independent check on parsing.
3. **Endocrine endpoint families** (`int_endocrine_endpoints`). 125 endpoints, mapped by
   rules in the model's SQL: ER agonist / antagonist / binding, AR agonist / antagonist /
   binding, steroidogenesis, thyroid.
   - H295R hormone-production assays are classified by assay, not by gene: they carry
     receptor-gene annotations that would otherwise misfile them.
   - 5 mapped endpoints are missing from the export and are listed, not dropped.
4. **Chemical-level activity** (`int_chemical_endpoint_activity`). For each chemical and
   endpoint:
   - active if at least half its samples are active (hit call ≥ 0.9, ToxCast's convention);
   - potency is the median AC50 of the active samples;
   - **specific** means active below the chemical's cytotoxicity lower bound.
5. **Evidence mart** (`mart_chemical_endocrine_evidence`). Endpoints tested, active,
   active-and-specific, and active-specific on **replicated samples**, plus the most potent
   specific AC50.
6. **Identity bridges.**
   - CosIng entry → DTXSID by CAS number against the ToxCast library (no API key). A
     chemical with no match is shown as *not tested*, never as inactive.
   - NHANES parent chemicals → DTXSID from PubChem by name: all 34 found, 31 of them in
     ToxCast.
7. **Product marts.** `dim_product`, `fct_product_ingredient` (with match confidence),
   `dim_chemical`, and `mart_product_endocrine_profile` (product × ingredient × endpoint
   family, with the evidence columns).
8. **Explorer** (`explorer/index.html`). Runs in the browser on DuckDB-WASM 1.32.0, with
   about 4.7 MB of parquet exported by `scripts/export_explorer_data.py`.
   - Search products, ingredients and chemicals.
   - Product pages show ingredients in label order, with match confidence and an evidence
     strip per ingredient.
   - Chemical pages show evidence per family and the products that contain the chemical.
   - Tested at desktop and phone width: no page overflow, no console errors.
9. **Tests and publishing.**
   - 77 pytest tests pass, including the new export parser.
   - A **known-answer data test** passes: estradiol and bisphenol A must be replicated ER
     agonists; sucrose must be ER-inactive.
   - `dbt build` passes 195 checks with 1 documented warning.
   - `make all` now rebuilds through the explorer data.
   - New `publish.yml` workflow: marts attached to a GitHub Release, and the explorer
     deployed to Pages only if the repo is public.

## What we found

- **Coverage:** 131,649 of 332,120 ingredient mentions (40%) link to a chemical ToxCast
  has tested. 821 distinct ToxCast chemicals appear in these 20,610 products.
- **ToxCast activity shrinks as the evidence standard rises.** Chemicals in products, per
  family:

| Family | Tested | Any active | Active below cytotoxicity | …and replicated |
|---|---|---|---|---|
| ER agonist | 758 | 234 | 164 | 16 |
| ER antagonist | 753 | 135 | 29 | 7 |
| ER binding | 359 | 83 | 50 | 6 |
| AR agonist | 758 | 90 | 61 | 2 |
| AR antagonist | 754 | 159 | 57 | 10 |
| AR binding | 357 | 94 | 43 | 2 |
| Steroidogenesis | 738 | 125 | 51 | 3 |
| Thyroid | 758 | 201 | 97 | 16 |

  A crude "contains an endocrine disruptor" flag would count the "any active" column. Most
  of those hits disappear once cytotoxicity and replication are required.
- **911 products** contain at least one ingredient with replicated, specific ER-agonist
  activity in ToxCast. That is a statement about lab hazard evidence, not about any
  product being harmful.
- **Reference chemicals** (ER agonist family) behave as the literature says:

| Chemical | Endpoints active / tested | Replicated specific | Most potent specific AC50 |
|---|---|---|---|
| 17β-estradiol | 9 / 11 | 9 | 0.00012 µM |
| Genistein | 15 / 15 | 12 | 0.015 µM |
| Bisphenol A | 18 / 19 | 8 | 0.16 µM |
| Butylparaben | 7 / 11 | 2 | 1.8 µM |
| Oxybenzone | 9 / 15 | 3 | 5.7 µM |
| Methylparaben | 2 / 9 | 0 | 64 µM |
| Sucrose | 0 / 9 | 0 | — |

- **An artefact caught.** Glycerol first appeared ER-active. Its hits come from a single
  sample in the AIME assays, with AC50 values around 0.0002 µM, almost certainly a curve fit
  extrapolated below the tested range. One of those endpoints (AIME "_Shift") compares
  potency with and without metabolism and isn't an agonist readout at all; it is now
  excluded. Glycerol's remaining hits are single-sample, so it no longer shows as
  *replicated*. This is exactly what ToxCast's missing curve-fit flags would catch (see
  below).

## Limits of this phase

- **No curve-fit caution flags, pathway models or dose equivalents.** The keyless export
  lacks ToxCast's curve-fit caution flags, the ER/AR pathway-model scores (EDSP21), the
  CERAPP/CoMPARA QSAR predictions, and the administered-equivalent doses (mg/kg/day), which
  would put lab potency next to a real-world dose. The replicated-sample column is a
  partial stand-in for the flags.
- **Identity is by CAS number only.** CosIng entries without a CAS number, or with a CAS
  number ToxCast doesn't use, count as not tested.
- **Label position is not a dose.** Ingredient lists don't give concentrations, so no
  product exposure can be derived from them.

## Decisions

1. **Hosting the explorer: decided 2026-09-25 — the repository stays private.** GitHub Pages
   needs a public repo on the free plan, so the explorer is not deployed. It is distributed
   instead as the marts attached to a GitHub Release (`.github/workflows/publish.yml`, run by
   hand), and it runs locally from a clone with `make explorer-data` and any static server —
   `python -m http.server --directory explorer`. Nothing about the explorer depends on Pages:
   it is a single HTML file reading parquet through DuckDB-WASM.

## Still open

1. **The missing ToxCast pieces.** Get them from either:
   - a free **CTX API key** (email `ccte_api@epa.gov`; only the ~850 relevant chemicals
     would be queried), or
   - the **7.5 GB summary zip**. Clowder can't serve parts of it, so it must be downloaded
     whole: about 3 hours here, and it needs disk space this machine doesn't have right now.
