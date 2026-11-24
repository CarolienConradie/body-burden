# Facts corrected in the portfolio and the project directory

Applied 2026-11-24, after the detectable-effect, controls and reproducibility work.

Both files are outside this repository, and each change sits on a branch called
`levelup/body-burden-facts`, cut from `origin/main`:

- `~/Documents/vibe-projects/developer-portfolio/src/data/projects.ts` (slug `body-burden`)
- `~/Documents/vibe-projects/project-directory/src/data/catalog/body-burden.ts`
  — **note:** the brief named `project-directory/src/data/projects.ts`, but that file holds only
  the shared tech glossary. The entry itself lives in `src/data/catalog/body-burden.ts`.

## A correction to this list

An earlier draft listed several facts as wrong — a "169-node" dbt project, Open Food Facts named
in place of Open Products Facts, a scheduled refresh described as failing, "95 pytest tests". It
was written against whatever branch those two repositories happened to have checked out, which
was behind their `origin/main`. **All of those were already fixed on `origin/main`.** The real
list was shorter, and is below. Read the working tree's branch before reporting a repository's
contents as stale.

## What was actually changed

### developer-portfolio

| Field | Was | Now |
|---|---|---|
| `stack` → Quality | "151 pytest tests" | **175**, plus the fixture run and `make verify` |
| `stack` → Statistics | survey models, mixtures, 11 sensitivities | adds minimum detectable effect, Freedman–Lane calibration, the controls |
| `stack` → CI/CD | one line | adds the fixture run, and the rebuild job re-deriving published numbers on Linux |
| `impact` | 3 bullets | adds what the null rules out, and the 52%-under-the-null line |
| `caseStudy` | 5 sections | adds **"A null worth reporting"** between the leads and the explorer |
| `caseStudy` → What's next | EPA dose estimates, publishing the explorer | leads with BKMR convergence and a negative-control outcome |
| `gallery` | 5 images | adds `body-burden-7.png` (copied from `docs/figures/detectable-effects.png`) |

Checked: `npm run typecheck` clean, 30 tests pass, `npm run build` succeeds, and the new case
study section and stack rows render on `/projects/body-burden`.

### project-directory

| Field | Was | Now |
|---|---|---|
| `testing` | "151 tests … in CI 134 pass and 17 skip" | **175 tests, 158 pass and 17 skip** — measured in a clean worktree with no `data/`, which is CI's condition |
| `testing` | "R — 18 helper checks" | **44**, plus every model script against the fixture |
| `testing` | — | adds `make verify` and the 17 hashed artefacts |
| `typeChecking` | "the three scripts" | **four** (`reproducibility.py` joined them) |
| `buildTools` | `make (setup / all / check / analysis)` | adds `verify` |
| `backend` | — | adds the MDE and permutation-calibration entry |
| `ci` → r-checks | "runs the R helper checks" | adds the fixture run, and why it matters |
| `ci` → rebuild | known-answer checks | adds the numeric drift check, and why hashes cannot be used across platforms |
| `showcase.todo` | "Check the first scheduled refresh (Monday 23 November)" | **removed** — that run passed |
| `setup` → refresh | action: check the 23 November run | note records that it passed; action "None — working" |
| `highlights` | 3 | adds the sized null, the 52% line, and the positive control |

Checked: `tsc --noEmit` clean, `npm run build` succeeds, and every new value renders on
`/project/body-burden` with no stale value left on the page.

## Left alone, deliberately

- `status: "Complete"` in both. Fair: the pipeline, the analysis and the explorer all run.
- "180 estimates, none surviving correction" — still exactly right, and now better supported.
- "Hosting: runs locally" — unchanged. The explorer is still not deployed anywhere.
- The portfolio's `learned` line about the 378-hour model. Still the best line in the entry.
- The portfolio's `hard` field, "Matching messy ingredient names to the right chemical." Sizing a
  null is arguably the harder thing now, but that is a claim about the project's character rather
  than a factual correction, so it is the owner's call.
