# Data engineering decisions

Why this project is built the way it is, and what each choice cost. The interesting entries are
the ones where the obvious approach failed and the workaround is visible in the code.

## The shape of it

```
raw (parquet, partitioned)  ->  dbt staging  ->  intermediate  ->  marts
        ^                            ^                                 |
   Dagster ingest assets      pandera contracts                  explorer + reports
        |                                                              |
   Python assets (entity resolution, NHANES analytic tables)  ->  R (survey models)
```

| Choice | Why | Cost |
|---|---|---|
| **DuckDB** as the warehouse | The whole thing has to run on a laptop from a free clone. DuckDB reads parquet in place, needs no server, and the same file drives the browser explorer through DuckDB-WASM | Single-writer. Dagster steps that write the warehouse cannot run in parallel with each other |
| **dbt-core** for SQL | Model-level lineage, generic + singular tests, and generated docs for free. Sources point at parquet through `external_location`, so raw files never get copied into the database | Source definitions embed a filesystem path, so `BODY_BURDEN_DATA` must be absolute — views bake it in |
| **Dagster** for orchestration | Software-defined assets make the dependency between *files Python writes* and *SQL that reads them* explicit, which is the exact edge that breaks in a plain dbt project | Asset selection syntax is subtle; getting it wrong broke CI for two phases (below) |
| **pandera** at the raw layer | Contracts belong where data enters, not after it has been reshaped | Another schema to keep in step with the source |
| **Python for entity resolution, R for the models** | `survey`, `gWQS`, `qgcomp` and `bkmr` have no equivalent in Python worth the risk | Two pinned environments (`requirements.lock`, `renv.lock`) and a CSV handoff |

## Decisions that came from something going wrong

### The CosIng exporter silently truncates at 10,000 hits

The EU cosmetic-ingredient API returns at most 10,000 documents per query and does not say so.
Range filters on `substanceId` proved unreliable as well, so a naive paginated pull looked
complete and was not.

**Fix:** slice the catalogue by disjoint *function* buckets using exact `terms` queries, then
assert coverage against the reported total before the load is accepted. The index also contains
duplicate documents, so raw rows are keyed on the document `reference` and staging de-duplicates
while recording `n_index_copies`.

### ToxCast without an API key

The EPA CTX API needs a key that must be requested by email. The full invitrodb summary is a 7.5 GB
zip and Clowder cannot serve byte ranges of it.

**Fix:** ToxCast publishes a **PubChem-format export**, one workbook per assay endpoint, under CC0
and with no key. Parsing 1,536 workbooks yields 3.33 million sample-level rows with hit call, AC50
and BMD. A free bridge from CosIng to DTXSID comes from CAS numbers in the ToxCast library, and
NHANES parent chemicals resolve through PubChem synonyms.

**What it costs, stated plainly:** no curve-fit caution flags, no ER/AR pathway-model scores, no
CERAPP/CoMPARA predictions, no administered-equivalent doses. The replicated-sample column is a
partial stand-in for the flags — and it earned its keep (below).

### Glycerol came out "ER-active"

An early mart showed glycerol as an ER agonist. Two causes, both real:

1. Its hits were single-sample with AC50 around 0.0002 µM — a curve fit extrapolated below the
   tested concentration range, which is precisely what ToxCast's missing caution flags exist to
   mark.
2. One endpoint family was wrong: AIME assays ending `_Shift` compare potency with and without
   metabolic activation and are not agonist readouts at all.

**Fix:** exclude `_Shift` endpoints by pattern, and add a replicate-support column so
single-sample activity can never present as established. DuckDB rejected `LIKE ... ESCAPE` here,
so the rule is written with `regexp_matches`. A **known-answer dbt test** now asserts that
estradiol and bisphenol A are replicated ER agonists and sucrose is not.

### Messy ingredient strings, and a frozen matcher

61,211 distinct strings across 20,610 products, in several languages, with OCR damage. The
pipeline is parse → normalise → exact → synonym → fuzzy (rapidfuzz) → embedding
(paraphrase-multilingual-MiniLM-L12-v2), and every stage may abstain.

The protocol matters more than the matcher:

- 500 strings sampled **before** the matcher existed, stratified into head/torso/tail by product
  frequency; 200 for tuning, **300 sealed**.
- The matcher was **frozen by file hash** (`config/resolution.frozen.json`) before the seal was
  broken, and the test evaluation ran **once**.
- Metrics are reported both per string and **mention-weighted**, because getting "aqua" right
  matters more than getting one tail string right.

Held-out test results: overall precision **0.90** (95% CI 0.86–0.94), recall **0.90** (0.86–0.93);
mention-weighted precision **0.96** (0.94–0.98), recall **0.96** (0.94–0.98). By stage, exact
matching is precise (0.97) and fuzzy and embedding are not (0.74 and 0.40), which is why every
fuzzy or embedding match is flagged **low confidence** in the marts — 80.1% of mentions are high
confidence, 5.5% low, 14.4% unmatched.

A parser defect found during labelling (locant commas splitting "1,2-hexanediol") forced a
version bump; the affected sample was **discarded unopened** and re-drawn rather than reused, and
the parser is now frozen on the **hash of its output**, not its source.

### NHANES files disagree with themselves across cycles

Assuming a variable lives in the same file every cycle is how NHANES analyses go quietly wrong.
Every column list in `src/body_burden/nhanes/assets.py` was read off the raw files first:

- 2013-14 has **no PFOA or PFOS in PFAS at all** — they are in the surplus-serum SSPFAS file, as
  linear and branched isomers, with their own weight. Hence the primary serum mixture is 2015-16
  only, and 2013-14 appears solely as sensitivity S8.
- Creatinine comes from ALB_CR, not from the phenols file (which carries it in one cycle only).
- 2011-12 cotinine is in COTNAL, which the source glob `COT*` picks up deliberately.
- `DMDEDUC2` codes 7 and 9 are "refused" and "don't know", **not** education levels. They were
  being modelled as two extra categories holding 1 and 2 people, which is also what made the WQS
  bootstrap fail: a resample missing those cells left a rank-deficient design.

### The CI failure that survived two phases

`make all` runs dbt before the Python assets that write the parquet some staging models read.
Building "all staging models" therefore failed in CI on a clean checkout while passing locally,
where the file already existed from an earlier run — the classic shape of a stale-state bug.

**Fix:** the `dbt` target selects
`(seeds or staging or intermediate) and not (key:"derived/*"+ or key:"marts/*")`, where the `+`
suffix means "and everything downstream". The derived-backed models are built later, by the
targets that also produce their inputs.

**What it cost:** two phases of red CI, because the fix sat uncommitted in a working tree while
the commits went out without it. The lesson is not about Dagster syntax; it is that a local
`make all` on a warm directory does not test what CI tests.

### Models that could not be run as pre-registered

Benchmarks were taken *after* pre-registration, which was the mistake:

| Model | Pre-registered | Measured | Now |
|---|---|---|---|
| WQS | 100 bootstraps × 100 holdouts | ~43 h for 36 fits, ~2 h per fit | 100 × 10, checkpointed per fit |
| BKMR | 20,000 iterations, full rank | **21 h per model** full rank; **0.30 h** with the predictive process, re-measured | 50-knot Gaussian predictive process, 20,000 iterations, 4 chains |

The BKMR row carries its own lesson: the 21-hour figure was measured on the **full-rank** model,
and the same deviation that cited it also adopted the 50-knot predictive process. Nobody
re-measured afterwards, so a 70-fold cost reduction went unnoticed and the iteration count stayed
halved for no reason. Re-measured, the slowest model costs 0.30 h at 20,000 iterations, the
pre-registered length is restored, and the four chains it now affords showed that 13 of the 18
models never converged ([convergence appendix](convergence.md)). **Re-measure a cost after you
change the thing it was measured on.**

Both cuts are logged with the measurement that forced them (deviations 9 and 10), and both weaken
those models toward finding nothing — the direction that flatters this project's null result,
which is why the design-based M1 and the cheap-and-exact M3 carry the conclusions.

The general lesson is in `docs/phase5_report.md`: **cost a model before pre-registering it**, and
pre-register the degrees of freedom, not just the covariate names. The pre-registered covariate
set turned out to need 23–26 parameters against 30 survey degrees of freedom (15 for a single
cycle), which no amount of computing power fixes.

## Reproducibility

- `make all` rebuilds everything from raw downloads through the frozen detection tiers; the two
  multi-hour mixture models sit behind `make analysis-slow`.
- Raw data is never committed — download scripts and a snapshot date are.
- `requirements.lock` (uv) and `r/renv.lock` pin both language environments.
- Pre-commit runs ruff, ruff-format and mypy (strict), refuses raw data, and verifies the analysis
  plan hash. CI runs the same gate, then rebuilds from raw on `main`.

## A receipt for every published number (2026-11-24)

`make all` rebuilds the warehouse. It does not rebuild the numbers in the reports: those come
from the R models, and until now nothing checked that re-running them reproduced what is
committed. A README can say "reproducible" without anything testing the claim.

**What was added.** `make verify` re-runs every fast model that writes a published number,
rebuilds the evidence file, and checks nothing moved; the slow ones (WQS, BKMR, the permutation
runs) are checked by hash. `docs/evidence/reproducibility.json` records what each of the 21
artefacts hashes to and which make target builds it.

**Two checks, because one would be wrong.** A hash is the complete check — every value in every
file — but it only holds on the machine that wrote it: the committed numbers came from macOS, and
CI rebuilds on Linux, where a different BLAS moves the last digits for no reason worth failing
over. So CI compares the numbers instead, within a relative tolerance of 1e-6, against an
evidence file rebuilt from data that job just derived from raw. It runs in the `rebuild` job,
which already has the data and the pinned R library, and adds about two minutes.

**What each check does not cover, said plainly.**

- The numeric comparison only sees values that reach `docs/evidence/phase5.json`. That is most of
  what the reports quote, but an estimate no report mentions can move without it noticing. The
  hashes are what cover those, and only on one machine.
- M2 (WQS) and M4 (BKMR) take hours, so `make verify` does not re-run them. Their hashes are
  recorded and checked, which catches a file that changed on disk, but nothing re-derives them.
  Saying so is the difference between a receipt and a claim.

**Two things it found immediately.** Hashing the files as bytes reported drift in three artefacts
that had not drifted at all: `validation.json`, `controls.json` and `phase5.json` stamp themselves
with the time they were written. JSON artefacts are now hashed over a canonical form with that
field removed. And the first version of `verify` rebuilt the analytic tables before checking the
models, which made a check of the models into a rebuild of their input; `analysis-models` now runs
them against tables already built.

**What it is worth.** M1 reproduces byte for byte: the same 300 estimates, hash
`6dae9c77f03621f4…`, in ten seconds. That was true before and nobody could have known it.
