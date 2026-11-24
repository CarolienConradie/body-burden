# Facts to update in the portfolio and the project directory

Written 2026-11-24, after the detectable-effect, controls and reproducibility work. Every "now"
figure below is checked against this repository; the "listed" column is what those two sites say
today.

Both files are outside this repository:

- `~/Documents/vibe-projects/developer-portfolio/src/data/projects.ts` (slug `body-burden`)
- `~/Documents/vibe-projects/project-directory/src/data/catalog/body-burden.ts`
  — **note:** the brief named `project-directory/src/data/projects.ts`, but that file only holds
  the shared tech glossary. The entry itself lives in `src/data/catalog/body-burden.ts`.

## Wrong today, regardless of the new work

| Where | Listed | Now | Note |
|---|---|---|---|
| portfolio `stack` → Quality | "95 pytest tests" | **175** | Was already stale at 151 before this work |
| directory `testing` | "pytest — 95 tests including data-invariant tests (per the README)" | **175** | Same |
| portfolio `stack` → Warehouse | "169 nodes" | **37 models, 3 seeds, 163 tests, 29 sources** (232 nodes) | The README states the breakdown, not a node count |
| directory `stack` → dbt | "staging → intermediate → marts on DuckDB, 169 nodes" | same as above | |
| portfolio `stack` → Data sources | "Open Beauty Facts / Open Food Facts" | **Open Beauty Facts / Open *Products* Facts** | Open Food Facts is a different database and is not used |
| directory `summary` and `sources` | "Open Beauty Facts / Open Food Facts" | same correction | Appears twice |
| portfolio `caseStudy` → What's next | "fixing the automatic data refresh" | **Done** — `refresh.yml` is green; it caught the November dump format change | Fixed in PR #2 |
| directory `nextSteps` | "Fix the failing scheduled refresh workflow" | **Remove** | Same |
| directory `gaps` → Scheduled data refresh | `status: "not-configured"`, "failed on its last run (2026-11-16)" | **Remove, or mark working** | Same |
| directory `ci` → refresh + publish | "the refresh run is currently failing" | **Remove that clause** | Same |

## New, worth adding

| Where | What to add |
|---|---|
| portfolio `impact` | Replace the third bullet or add: **"Says what the null rules out: 3.2% per doubling in the best-powered arm, 19% in the weakest"** — this is the single most distinguishing fact about the project |
| portfolio `impact` | **"Chance alone produces a 'significant' result here half the time; the analysis produced none"** |
| portfolio `stack` → Statistics | Add **"minimum detectable effect per estimate"**, **"Freedman–Lane permutation calibration"**, **"positive and negative controls through the same estimation path"** |
| portfolio `stack` → Quality | Add **"every model script run against a synthetic fixture in CI"** and **"`make verify` re-derives every published number"** |
| portfolio `stack` → CI/CD | Add **"re-derives the published numbers from raw on Linux and fails if one has moved"** |
| portfolio `caseStudy` → What's next | Replace with: **"Proper BKMR convergence diagnostics (R-hat across chains), and a negative-control outcome, which needs a variable the analytic table does not yet carry."** EPA CTX key stays |
| portfolio `caseStudy` | Consider a new section, **"A null worth reporting"**: the study could have found a 3.2% difference per doubling in men and did not; in the serum arm in women it could only have found 19%, so that null says nothing. Naming which nulls are worth something is the point |
| portfolio `gallery` | Add `docs/figures/detectable-effects.png` — "Every estimate sits below what its own model could detect" |
| directory `stack` → R | Add the four new scripts: `mde.R`, `controls.R`, `permute.R`, `fixture.R` + `test_models.R` |
| directory `testing` | Add **"R: 44 helper checks, plus every model script against a synthetic fixture with a planted effect"** |
| directory `ci` → check | Add **"runs the model scripts against a synthetic fixture"**; add a `verify` entry for the rebuild job's numeric drift check |
| directory `gaps` | Add **"BKMR convergence"**: `status: "known-limitation"` — single chain, single seed, no R-hat; three chains did not settle. Add **"negative-control outcome"**: needs a non-endocrine outcome the analytic table does not carry |

## Unchanged, and still true

- `status: "Complete"` — fair. The pipeline, the analysis and the explorer all run.
- "180 estimates, none surviving correction" — still exactly right, and now better supported.
- "Analysis plan locked before looking at any results" — unchanged; the hash still verifies.
- "Hosting: runs locally" — unchanged. The explorer is still not deployed.
- The learned line, "Check how long an analysis will take before committing to it. One of mine
  would have run for 378 hours." — still the best line in the entry.

## One judgement call

The portfolio's `hard` field says **"Matching messy ingredient names on product labels to the
right chemical."** That was true when written. The harder thing now is arguably **"Saying what a
null result actually rules out, and proving the analysis could have found an effect if there had
been one."** The matcher is a known problem with known techniques; sizing a null is the part most
projects skip. Worth considering, but it is a claim about the project's character, so it is the
owner's call rather than a factual correction.
