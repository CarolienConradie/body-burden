# body-burden

**Which endocrine-active chemicals turn up in cosmetics, sunscreen, personal care and household
products — and does *measured* human exposure to them track with sex hormones?**

A production-grade pipeline from 105,370 product labels to laboratory bioactivity, and a
pre-registered survey analysis of 3,179 US adults' biomonitoring data. Everything runs on free,
public data with open-source tools.

> **Hazard is not risk.** A laboratory hit means a chemical *can* act on a hormone target at some
> concentration in a dish. It says nothing about how much reaches a person from a product. There
> is no product "toxicity score" here, because no single number could honestly carry that meaning.
> This is research and education, **not medical advice**.

## Highlights

The short version, with the numbers a reviewer would want to check first. Every figure below is
read from a result file into [`docs/evidence/phase5.json`](docs/evidence/phase5.json). `make
verify` re-runs the fast models and fails if any of those numbers has moved; WQS, BKMR and the
permutation runs take from half an hour to hours, so their result files are checked by hash.

- **The null is sized, not just stated.** In men's urinary models the typical estimate could have
  detected a **3.2% difference per doubling** of exposure and did not, so an effect much above
  that would probably have shown up. In the serum PFAS arm in women the typical figure is
  **18.9%**, which leaves almost everything possible. Not one of the 180 pre-registered estimates
  was large enough that its own model would have found it 80% of the time.
  ([how](docs/phase5_report.md#what-could-this-study-have-found))
- **The estimation path can find a real effect.** Sent through unchanged, serum cotinine against
  total testosterone in men returns **+0.91% per doubling (p = 0.0023)** — the direction
  replicated in these cycles. A null from a path that can only produce nulls would be worth
  nothing.
- **"9 expected by chance" is now measured, and the correction is weaker than its name.**
  Refitting all 180 estimates 200 times under a Freedman–Lane null gives a median of **11** nominal
  hits (90% of runs: 5–17), so the observed 10 is ordinary. More usefully: because
  Benjamini–Hochberg is applied within nine separate families of twenty, this design reports a
  surviving association **in 52% of runs when nothing at all is going on**. It reported none.
- **The mixture model was made to prove it converged, and mostly could not.** Run with four
  chains at the pre-registered 20,000 iterations instead of one chain at 10,000, **5 of the 18
  BKMR models are reportable** on split R̂ < 1.05 and an effective sample size of 400 across every
  monitored parameter. The worst of the 13 that fail scores **1.621** on split R̂, where the superseded
  single-chain diagnostic put it at 0.48 of a posterior SD — mid-range on its own scale. Two
  intervals this project had published are withdrawn, and **every one of the five it can still
  report contains zero**. Exactly one interval in the grid excludes zero, and it is not among
  them: its worst-mixing parameter had **53 effective draws of the 40,000 retained**.
  ([appendix](docs/convergence.md))
- **The code that writes the findings is tested.** Every model script runs end to end in CI
  against a synthetic fixture with one effect planted in it — two to three minutes, against the
  hour the real rebuild takes. The positive control *fails* on that fixture, by design, which is
  what proves it is a real test.
- **Reproducibility is a check, not a claim.** `make verify` re-derives every published number;
  M1 returns the same 300 estimates, byte for byte (`6dae9c77f03621f4…`), in ten seconds. CI
  re-derives them from raw on Linux and compares numerically, since hashes cannot survive a
  platform change.
- **The honest ceiling is written down.** [What a next study would need](docs/next_study.md) turns
  the detectable effects into sample sizes: answering the PFAS question in women to a 5%
  resolution needs ~4,600–5,000 women per stratum, where NHANES supplies about 300. Fifteen cycles
  of pooling would take thirty years, over which PFOA levels have halved. It is not a question
  more NHANES can answer.

## Headline findings

**1. Laboratory activity shrinks dramatically as the evidence standard rises.** Of 758 chemicals
in these products tested for oestrogen-receptor agonism, 234 show some activity — but only 164
below the concentration that kills the cells, and only **16** with replicated samples. A crude
"contains an endocrine disruptor" flag would count the first column.

![Endocrine activity by family under four escalating evidence standards: tested, any active,
active below cytotoxicity, and replicated](docs/figures/evidence-shrinkage.png)

| Family | Tested | Any active | Below cytotoxicity | …and replicated |
|---|---|---|---|---|
| ER agonist | 758 | 234 | 164 | 16 |
| AR antagonist | 754 | 159 | 57 | 10 |
| Thyroid | 758 | 201 | 97 | 16 |

**2. Measured exposure does not track with sex hormones.** Across **180 pre-registered estimates**
(3 hormones × 3 strata × 20 exposures) in 3,179 adults, **none survives correction for multiple
testing**. Ten are nominally significant; the smallest q-value is 0.22. Refitting the entire grid
200 times under a null built by Freedman–Lane permutation puts the median at 11 nominal hits
(90% of runs: 5 to 17), and shows this design reporting a surviving association **about half the
time when nothing at all is going on**. It reported none. Quantile g-computation agrees: 0 of 18 mixture models survive. Weighted quantile
sums put 4 of 36 fits under q = 0.05, but each of those corrections covers only two tests, so they
are nominal results, and half of all WQS fits come back pointing against the direction they were
built for ([why that matters](docs/phase5_report.md#the-models)).

![180 pre-registered estimates with confidence intervals, nearly all crossing zero](docs/figures/m1-intervals.png)

That null is the finding. It was pre-registered as a possible answer; the pipeline that produced
it passes eight known-answer checks that would catch a broken survey design; and the estimation
path that produced it **can** find a real association — sent through unchanged, serum cotinine
against total testosterone in men comes back at +0.91% per doubling (p = 0.0023), the direction
replicated in these cycles.

**3. How big a null, exactly.** A null is only a result if the study could have found the effect
it rules out, so every primary estimate carries the smallest effect it could have detected 80% of
the time, at its own correction threshold. In men's urinary models the median is **3.2% per
doubling** of exposure, so an effect much larger than that would probably have been seen. In the
serum PFAS arm in women the median is **19%**, which leaves almost everything possible: those 60
estimates are consistent with a real effect and with none. Not one of the 180 estimates was large
enough that its own model would have found it 80% of the time.

![Observed effects against what each model could detect, and the median detectable effect per
stratum](docs/figures/detectable-effects.png)

The largest association in the whole grid — PFNA against estradiol in premenopausal women, −13.1%
per doubling — sits below even that cell's bare significance threshold of 20.1%. That model had
**17% power** to find an effect of the size it reported. Across both arms, 660 estimates, exactly
one was large enough for its model to be powered to find it, and it is the same single row that
survived correction ([post-hoc addendum](docs/analysis_plan_deviations.md#addendum-what-this-study-could-have-detected-post-hoc-2026-11-23)).

**4. Two leads, reported at their real strength.** Propylparaben vs total T3 in women survives
correction (q = 0.029) at about **1% per doubling** of exposure — 1 of 240 estimates, one survey
cycle. And in a sensitivity analysis only, 2013–14 surplus-serum PFOA vs estradiol in men
(q = 0.008), while the 2015–16 primary estimate disagrees.

**5. Dropping the survey weights manufactures findings.** The unweighted sensitivity analysis is
the *only* variant of ten that produces anything surviving correction. That is a lesson about
method, not a discovery about chemicals.

**6. The sunscreen question cannot be answered the way people ask it.** Urinary benzophenone-3
spans three orders of magnitude (median 18.3 ng/mL, P95 1,120). The FDA's widely quoted 0.5 ng/mL
figure is a *plasma* concentration under maximal-use dosing; NHANES measures *total* BP-3 in spot
urine under ordinary use. A literature search for a conversion is
[logged](docs/analysis_plan_deviations.md) and none qualifies, so the comparison is refused rather
than fudged.

## What it looks like

**The explorer** — a product's ingredients in label order, each matched to a chemical, each with
an evidence strip per endocrine family. Ingredients ToxCast never tested say so; nothing carries a
score. Runs entirely in the browser on DuckDB-WASM over ~4.5 MB of parquet.

It opens on findings rather than an empty search box: how many chemicals are both on a label here
and measured in people, what a stricter evidence standard does to the activity counts, what the
most-listed chemicals are, and a random product to start from. Every number in that view is
queried from the parquet in the browser, so none of them is typed in. The plain-language question
pages also quote published studies; those figures are typed, and each is cited with a PubMed ID
that resolves.

It also carries the human half: a panel reporting that across 180 pre-registered estimates in
3,179 adults, none survived correction — read from the same evidence file the reports quote, so
the page cannot drift from the analysis. A hazard browser without that panel is the misuse
[`docs/ethics.md`](docs/ethics.md) warns about.

**And it answers "how harmful is it" the only honest way: by citing whoever already decided.**
Each chemical page shows its EU cosmetic-annex status — prohibited, restricted with a maximum
concentration, or permitted as a colorant, preservative or UV filter — plus, in local builds,
how many products have been reported to California's Safe Cosmetics Program as containing it
(the hosted explorer leaves that count out; see [`DATA_LICENSE.md`](DATA_LICENSE.md)). Those are other
bodies' determinations with links, not a score this project invented, and the page says plainly
that a regulation is about a use and a dose while an assay hit is about a concentration in a
dish.

![Product page in the explorer](docs/screenshots/explorer-product.png)

**A chemical page** — octinoxate, a common UV filter: tested and inactive in most families, and
active in the thyroid family *only at cytotoxic concentrations*, which is the distinction a
"contains an endocrine disruptor" label would erase.

![Chemical page in the explorer](docs/screenshots/explorer-chemical.png)

**The asset graph** — five groups from raw ingestion through resolution and the warehouse to the
biomonitoring analysis, with dbt models as first-class assets alongside the Python ones.

![Dagster global asset lineage](docs/screenshots/dagster-asset-graph.png)

![Dagster asset catalog](docs/screenshots/dagster-catalog.png)

**The dbt docs site** — `make docs` builds a static site with lineage, tests and a project
overview that leads with what the evidence can and cannot support.

![dbt documentation site](docs/screenshots/dbt-docs.png)

## What this project demonstrates

| Skill | Where to look |
|---|---|
| Orchestration with software-defined assets | [`src/body_burden/defs.py`](src/body_burden/defs.py) — Dagster multi-assets, daily snapshot partitions, static cycle partitions, dbt integration |
| Analytics engineering | [`dbt/`](dbt/) — staging → intermediate → marts on DuckDB: 37 models, 3 seeds and 163 generic, singular and known-answer tests over 29 sources |
| Data contracts | [`src/body_burden/ingest/`](src/body_burden/ingest/) — pandera models at the raw layer |
| Hard entity resolution, honestly evaluated | [`src/body_burden/resolution/`](src/body_burden/resolution/), [model card](docs/model_card.md) — 5-stage matcher, 500-string gold set sampled before the matcher existed, 300 sealed until the matcher was frozen by file hash, evaluated once |
| Survey statistics | [`r/`](r/) — `survey` design-based models, WQS, quantile g-computation, BKMR, 11 sensitivity analyses, and a minimum-detectable-effect analysis that says what each null rules out |
| Pre-registration and research integrity | [analysis plan](docs/analysis_plan.md) (SHA-256 locked, enforced by hook and CI) and its [deviations log](docs/analysis_plan_deviations.md) — 10 deviations, 19 clarifications, each dated with its cost |
| Reproducibility | `make all` from raw downloads; `make verify` re-runs the fast models and fails if a published number moved; a [receipt](docs/evidence/reproducibility.json) hashing all 21 artefacts, the slow ones included; `requirements.lock` + `r/renv.lock`; raw data never committed |
| Engineering quality | ruff; mypy `--strict` on `src/` and the scripts that write published numbers; 205 pytest tests (186 run in CI; 19 need the built data), including data invariants and checks on the published evidence; R helper checks, known-answer checks, and every model script run against a synthetic fixture in CI; pre-commit; GitHub Actions |
| Knowing what the data cannot say | [`docs/ethics.md`](docs/ethics.md), [`docs/model_card.md`](docs/model_card.md) |

## Quick start

```bash
make setup   # pinned Python 3.12 environment + pre-commit hooks
make all     # public raw data -> contracts -> dbt -> resolution -> marts -> detection tiers
make check   # ruff, mypy --strict, pytest
make verify  # re-derive every published number and fail if one has moved
```

The survey analysis needs R 4.6.1 and the library pinned in `r/renv.lock` (restore it with
`renv::restore()` from `r/`; [`r/install.R`](r/install.R) shows how it was built). On Linux, renv
builds some packages from source and needs their system libraries first (Ubuntu:
`sudo apt-get install libfontconfig-dev libfreetype-dev libharfbuzz-dev libfribidi-dev libpng-dev
libxml2-dev libuv1-dev zlib1g-dev`), exactly as CI does in
[`.github/actions/setup-r-env`](.github/actions/setup-r-env/action.yml):

```bash
make r-test          # checks on the R helpers every model uses (no data needed)
make analysis        # M1, M3, sensitivities, thyroid arm, sunscreen, detectable effects (minutes)
make analysis-slow   # M2 WQS and M4 BKMR (hours; both checkpoint or parallelise)
```

## How it fits together

```
Open Beauty Facts   ─┐
Open Products Facts ─┼─> products ─> ingredient mentions ─> [matcher] ─> chemicals ─┐
CSCP                ─┘                                                              │
EU CosIng ───────────> chemical identity (CAS/DTXSID) ──────────────────────────────┤
ToxCast v4.3 ────────> endocrine endpoints ─> chemical activity ────────────────────┴─> product
                                                                                        profiles
NHANES 2011–16 ──────> analytic tables ─> detection tiers ─> M1/M2/M3/M4 ─> findings      + explorer
```

The two halves meet **at the chemical, never at the person**: nobody in NHANES is linked to any
product here.

## Data sources

All public and free, and no private API key is needed (CosIng's search uses the key its own public
website ships with). Verified before any pipeline code was written —
[Phase 1 report](docs/phase1_source_verification.md),
[evidence](docs/evidence/source_verification.json).

| Source | Licence | Used for |
|---|---|---|
| Open Beauty Facts / Open Products Facts | ODbL 1.0 (database), DbCL 1.0 (contents) | Products and ingredient lists |
| EU CosIng | CC BY 4.0 | Cosmetic ingredient names, synonyms, CAS, EU annex status |
| California Safe Cosmetics Program (CSCP) | None stated; a California public record, used with attribution | Products reported to contain listed chemicals |
| EPA ToxCast invitrodb v4.3 (PubChem-format export) | CC0 | Bioactivity: hit calls, AC50, cytotoxicity |
| PubChem | Public domain | Synonyms, registry IDs, molar masses |
| CDC NHANES 2011–16 | Public domain | Biomonitoring, hormones, covariates, survey design |

**The explorer is live at [body-burden-explorer.vercel.app](https://body-burden-explorer.vercel.app).**
It is static — the page queries its parquet in the browser with DuckDB-WASM — so `make
explorer-site` builds the hosted copy into `build/explorer-site/` and
`vercel deploy build/explorer-site --prod --name body-burden-explorer` publishes it. That copy is
exported with `--public`, which leaves out the California CSCP counts (see
[DATA_LICENSE.md](DATA_LICENSE.md)). From a clone, `make explorer-data` then `make explorer`
serves the full local copy on port 8765. The marts it reads can be published as GitHub Release assets by `publish.yml`, which
has not been run yet.

**Known gap:** the EPA CTX API needs a key requested by email, so this project has no curve-fit
caution flags, no ER/AR pathway-model scores, no CERAPP/CoMPARA predictions, and no
administered-equivalent doses — the last being exactly what would place lab potency next to a
real-world dose. Documented rather than worked around.

## Documentation

| | |
|---|---|
| [Pre-registered analysis plan](docs/analysis_plan.md) | Hash-locked before any outcome was examined |
| [Deviations log](docs/analysis_plan_deviations.md) | Every later decision, dated, with its cost |
| [Model card](docs/model_card.md) | Both models: what they do, how they fail, what they cannot support |
| [Ethics and limitations](docs/ethics.md) | How this could be misused and what stops it |
| [Data engineering decisions](docs/data_engineering_decisions.md) | Why it is built this way and what each choice cost |
| [Data model and lineage](docs/data_model.md) | Target schema |
| [Mixture methods compared](docs/method_comparison.md) | qgcomp vs BKMR vs WQS on direction, magnitude and top-weighted chemicals |
| [Convergence appendix](docs/convergence.md) | The 13 BKMR models that failed their diagnostics, what was withdrawn because of them, and what the superseded diagnostic missed |
| [What the null rules out](docs/phase5_report.md#what-could-this-study-have-found) | The smallest effect each model could have detected, and which nulls are therefore informative |
| [What a next study would need](docs/next_study.md) | Sample sizes, exposure contrast and the three design mistakes not to repeat |
| [Controls and calibration](docs/phase5_report.md#can-this-analysis-find-anything-and-is-9-expected-by-chance-true) | A positive control through the same estimation path, and what chance alone produces in this grid |
| [Reproducibility receipt](docs/evidence/reproducibility.json) | Every artefact a published number comes from, what it hashes to, and which check covers it |
| [60-second demo](docs/demo.md) | What to show, in what order, and what to say |
| Phase reports | [1 sources](docs/phase1_source_verification.md) · [2 ingestion](docs/phase2_report.md) · [3 entity resolution](docs/phase3_report.md) · [4 bioactivity](docs/phase4_report.md) · [5 epidemiology](docs/phase5_report.md) |

## Licence

Code: MIT ([`LICENSE`](LICENSE)). Data built from the sources above keeps their terms: the
product-derived files are ODbL 1.0, CosIng requires attribution under CC BY 4.0, and CSCP states
no licence. [`DATA_LICENSE.md`](DATA_LICENSE.md) lists each file and what it carries.

## What I would do differently

- **Cost a model before pre-registering it — then re-measure after you change it.** BKMR at the
  pre-registered 20,000 iterations measured out at 21 hours *per model*, 378 hours for the grid,
  and that became a deviation halving the iterations. The same deviation also adopted a 50-knot
  predictive process, and nobody re-measured: the real cost is **0.30 h per model**, 70 times
  cheaper. The iteration count stayed halved for two months for no reason. The five-minute
  benchmark that would have caught the first problem would also have caught the second, and it
  now lives in [`scripts/bkmr_benchmark.py`](scripts/bkmr_benchmark.py).
- **Pre-register the degrees of freedom, not just the covariate names.** The pre-registered
  covariate set needs 23–26 parameters against 30 survey degrees of freedom (15 for a single
  cycle), which is discoverable before touching any data.
- **Assert covariate domains, not just exposure domains.** Education codes 7 and 9 ("refused",
  "don't know") were being modelled as education levels. A raw-layer contract on demographics
  would have caught it; the exposures had one and the demographics did not.
- **Test CI's condition, not a warm working directory.** The rebuild job failed for two phases on
  a state a local `make all` can never reproduce, because the files were already there.
