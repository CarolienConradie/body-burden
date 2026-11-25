# What a study built to answer this would need

**Post-hoc design note, written from this project's own detectable-effect analysis
([addendum](analysis_plan_deviations.md#addendum-what-this-study-could-have-detected-post-hoc-2026-11-23)).
It makes no claim about any chemical.** Its only purpose is to say what it would take to do
better, in numbers someone can check, so that a null result leaves behind a design rather than a
shrug.

## Where this study actually stands

The minimum detectable effect in each cell (80% power, at the correction threshold the analysis
applied) is what a successor has to beat:

| Cell | n per estimate | Detectable now | n for 5% | n for 3% |
|---|---|---|---|---|
| Urinary, men | ~1,450 | 3.2% | 600 | 1,700 |
| Urinary, postmenopausal | ~715 | 6.8% | 1,330 | 3,700 |
| Urinary, premenopausal | ~605 | 7.9% | 1,520 | 4,200 |
| Serum PFAS, men | ~725 | 7.9% | 1,830 | 5,080 |
| Serum PFAS, postmenopausal | ~360 | 18.7% | 5,050 | 14,000 |
| Serum PFAS, premenopausal | ~300 | 19.6% | 4,620 | 12,830 |

Sample sizes assume the detectable effect shrinks as 1/√n with the design effect, exposure
variance and covariate set held fixed. That is the optimistic reading: it credits a larger survey
with no new heterogeneity.

**The headline is the bottom two rows.** Answering the PFAS-and-estradiol question in women to a
5% resolution needs roughly **4,600–5,000 women per menopausal stratum**. NHANES supplies about
300 in a two-cycle subsample. Pooling cycles until the number arrives means about **fifteen
cycles — thirty years** — over which PFOA and PFOS serum levels have fallen by more than half, so
the pooled population is not one population. **This question cannot be answered by waiting for
more NHANES.** It needs a different study.

## Three levers, in order of how much they buy

**1. Stop measuring exposure once.** A single spot urine for a chemical that clears in hours is
the dominant error here, and it attenuates every estimate toward zero. Two or three urines per
participant, averaged, recovers a large share of the lost signal — cheaper per unit of power than
recruiting the same gain in participants, because it multiplies the exposure signal rather than
dividing the noise. Any successor that keeps the single spot sample will reproduce this null at
whatever size it reaches.

**2. Buy exposure contrast rather than sample size.** The estimates are per doubling, so what
matters is the spread of log exposure, not the number of people. Urinary BP-3 already spans three
orders of magnitude in NHANES (P50 18.3 ng/mL, P95 1,120), and that wide contrast is one reason
the urinary arm reaches 3.2%. A sampling frame built to include high-exposure groups — occupational
users, heavy sunscreen users, a recruited high-tertile stratum — gets more contrast per person
than a general-population survey can.

**3. Then, and only then, add people.** The table above is the price if levers 1 and 2 are
declined.

## What should not be repeated

- **Do not pre-register a covariate set without the degrees of freedom.** 23–26 parameters against
  30 design df drove the serum arm's residual df negative (deviation 8). It cost precision in
  exactly the cells that could least afford it, and it was arithmetic available before any data.
- **Do not pre-register a model without costing it — and re-measure the cost after you change the
  model.** BKMR at the registered 20,000 iterations measured out at 378 hours for the grid; WQS at
  43. Both were cut. But the BKMR measurement was taken on the full-rank model, and the same
  deviation replaced it with a 50-knot predictive process; re-measured, the grid costs **0.30 h
  per model**, so the iteration count had been halved for nothing. The pre-registered length is
  restored, and the four chains it affords showed that 13 of the 18 models never converged.
- **Pre-register the convergence rule, not just the run length.** This study had no stated
  threshold for BKMR convergence: a half-chain gap was printed beside each estimate as a caveat
  and the estimates were reported anyway. A rule fixed in advance — split R̂ and effective sample
  size, on every monitored parameter, with a number — is what turns a diagnostic into a gate.
- **Diagnose the surface properly.** `bkmr::kmbayes` only reconstructs the exposure-response
  surface when `est.h = TRUE`, which costs a 20,000 × n matrix per chain and a reconstruction at
  every iteration. This analysis monitors the parameters that determine the surface instead, which
  is defensible but is not the same thing; a study with the compute to spare should monitor h
  itself. ([why](convergence.md#a-monitored-parameter-that-monitored-nothing))
- **Do not report a mixture method that cannot use the design** as though it carried the same
  weight as one that can. M2 and M3 take sampling weights only; M4 takes none. Design-based
  inference lived in M1 here, and should again.

## What this study is good for

The urinary arm in men is the part worth building on: 1,450 people, sixteen chemicals modelled
continuously, a 3.2% detectable effect, and a flat result. For phthalates and testosterone — the
hypothesis with the most prior literature behind it — that is a usable upper bound, and a
successor can treat it as a prior rather than starting over.
