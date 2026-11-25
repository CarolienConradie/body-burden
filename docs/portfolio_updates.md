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

---

## A second round, after the BKMR convergence work (2026-11-25)

The facts above were applied and committed. The convergence work that followed changed some of
them again. **Applied to both repositories' working trees on 2026-11-25, not yet committed.**

The test counts here were re-measured on the day, not carried over from the plan above: the
convergence work kept adding tests while that plan was being written, so every figure in it was
stale by the time it was applied. The CI pass/skip split was measured by running the suite against
a copy of the tree with `data/` absent, which is the condition CI runs in — **174 pass, 19 skip
of 193** — rather than inferred from the number of skip guards.

| Repository | Field | Was | Now |
|---|---|---|---|
| developer-portfolio | `stack` → Quality | 175 pytest tests; "R helper and known-answer checks" | **193** pytest tests; **75** R helper checks; the fixture item carries its **36** checks |
| developer-portfolio | `impact` | — | added: convergence diagnostics failed 13 of 18 mixture models and withdrew two published intervals |
| developer-portfolio | `caseStudy` | — | added "The diagnostics took results back", before the explorer section |
| developer-portfolio | `caseStudy` → What's next | led with BKMR convergence | leads with the negative-control outcome, then monitoring the exposure-response surface directly |
| project-directory | `testing` | 175 tests, 158 pass and 17 skip | **193 tests, 174 pass and 19 skip** |
| project-directory | `testing` | R — 44 helper checks, fixture 25 | **75** helper checks, fixture **36** |
| project-directory | `testing` | 17 artefacts hashed | **19** (the BKMR diagnostics file and the cost benchmark) |
| project-directory | `typeChecking` | the four scripts | the **five** scripts (`bkmr_benchmark.py` writes a published number) |
| project-directory | `ci` → r-checks | runs the 44 helper checks | runs the **75** helper checks |
| project-directory | `highlights` | — | added the split R̂ / ESS result and the withdrawal |

Both repositories build, lint and test clean after the change (portfolio: 30 vitest tests;
directory: `tsc -b && vite build` plus its live-build check). Each already carried an unrelated
uncommitted change to its property-cortex entry, which was left alone — so a commit here should
stage only the body-burden file or hunks.

**One claim to retire rather than update — which turned out not to exist.** Any text presenting
BKMR as supporting a direction in the premenopausal PFAS–estradiol cell would now be wrong, since
that model fails its diagnostics. Both entries were searched for it: neither claims three mixture
methods agree anywhere, so there was nothing to retire.

**One claim worth adding, because it is the most interesting thing here.** The convergence work
*removed* results. It withdrew both intervals the project had published from its mixture model,
including the only one in the grid that excluded zero, whose worst parameter was down to 53
effective draws of the 40,000 retained. An entry that lists only things found is less honest
than one that mentions something unfound on purpose.
