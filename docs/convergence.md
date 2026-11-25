# M4 convergence appendix

Where the BKMR models that failed their diagnostics are recorded, and what was withdrawn because
of them.

The short version: of the 18 Bayesian kernel machine regressions in the plan's grid, **5 are
reportable and 13 are not**, and the two intervals this project previously published from M4 are
both in the second group. Nothing in M4 now supports a claim about any chemical.

## What changed

The first version of this model ran **one chain of 10,000 iterations** and judged convergence by
splitting that chain in half and comparing the two halves, in units of the estimate's own
posterior standard deviation. Three things were wrong with that.

1. **One chain cannot tell you it reached the right place, only that it stayed where it went.**
   A sampler stuck in one mode produces two identical halves.
2. **The diagnostic was computed on one scalar** — the reported median-to-75th-percentile
   contrast — so it could not see a bandwidth, a selection indicator or a covariate coefficient
   that never mixed.
3. **It had no effective-sample-size component**, so a chain that wandered slowly but
   symmetrically looked fine.

It now runs **4 chains of 20,000 iterations with 10,000 burn-in** — the length
[the plan pre-registered](analysis_plan.md) — and the rule is split R̂ and effective sample size
across chains, on every monitored parameter.

The pre-registered length was restored because the reason for cutting it turned out not to hold.
[Deviation 10](analysis_plan_deviations.md) halved the iterations on a measured cost of **21 hours
per model**, but that measurement was taken before the same deviation adopted a 50-knot Gaussian
predictive process, and nobody re-measured afterwards. Measured on the model as it is actually
fitted ([`docs/evidence/bkmr_convergence.json`](evidence/bkmr_convergence.json)), the slowest
model costs **0.054 s per iteration — 0.30 h at 20,000 iterations**, not 21.

## The rule

A model is reportable only if **every** monitored parameter has split R̂ < 1.05 and an effective
sample size of at least 400, pooled across the four chains. The limits live in one place
(`RHAT_LIMIT` and `ESS_LIMIT` in [`r/common.R`](../r/common.R)) and a test asserts that the R and
the Python side read the same numbers, because two copies of a threshold drift.

Monitored, per model: the residual variance, the kernel scaling, every covariate coefficient,
every exposure bandwidth, and every exposure selection indicator — **57 parameters** for a urinary
model (16 exposures) and **31** for a serum one (4). Split R̂ is implemented from first principles
in `r/common.R` and checked against a hand calculation in `r/test_helpers.R`; effective sample
size comes from `coda`.

Failing models are not deleted. They are listed below and in
`data/results/m4_bkmr.csv`, with their R̂, their effective sample size and the name of their
worst-mixing parameter, and the report script puts them in a separate
`estimates_did_not_converge` list so that an estimate nobody should be reading cannot be picked up
by accident.

## The 18 models

Estimates are the change in the **standardised** log outcome when every exposure moves together
from its median to its 75th percentile, so they are in standard deviations, not per cent.

| Mixture | Outcome | Stratum | n | Estimate (SD) | 95% interval | R̂ | ESS | Worst parameter | Reportable |
|---|---|---|---:|---:|---|---:|---:|---|---|
| serum | SHBG | postmenopausal | 357 | −0.052 | −0.132 to +0.028 | 1.004 | 1407 | `delta_LBXPFHS` | yes |
| serum | testosterone | men | 734 | −0.005 | −0.053 to +0.044 | 1.005 | 1721 | `lambda` | yes |
| serum | testosterone | postmenopausal | 364 | +0.004 | −0.098 to +0.106 | 1.006 | 955 | `r_PFOS` | yes |
| urinary | SHBG | men | 1368 | +0.048 | −0.010 to +0.107 | 1.011 | 557 | `delta_URXTRS` | yes |
| serum | testosterone | premenopausal | 305 | +0.016 | −0.101 to +0.133 | 1.012 | 1077 | `lambda` | yes |
| urinary | SHBG | postmenopausal | 695 | −0.016 | — | 1.017 | 365 | `delta_URXMIB` | no — ESS |
| urinary | testosterone | premenopausal | 618 | +0.149 | — | 1.094 | 268 | `delta_sumDEHP` | no |
| serum | SHBG | premenopausal | 295 | +0.011 | — | 1.095 | 884 | `delta_LBXPFHS` | no |
| serum | estradiol | postmenopausal | 361 | +0.036 | — | 1.097 | 694 | `lambda` | no |
| urinary | estradiol | postmenopausal | 713 | −0.110 | — | 1.104 | 421 | `delta_URXDCB` | no |
| urinary | estradiol | premenopausal | 613 | +0.052 | — | 1.129 | 355 | `r_URXMIB` | no |
| serum | estradiol | men | 733 | −0.044 | — | 1.132 | 393 | `lambda` | no |
| serum | estradiol | premenopausal | 304 | −0.347 | — | 1.164 | **53** | `r_PFOA` | no |
| urinary | estradiol | men | 1484 | −0.035 | — | 1.179 | 236 | `beta_22` | no |
| urinary | testosterone | postmenopausal | 735 | −0.153 | — | 1.221 | 287 | `delta_sumDEHP` | no |
| urinary | SHBG | premenopausal | 576 | +0.155 | — | 1.259 | 363 | `delta_URXMEP` | no |
| serum | SHBG | men | 706 | −0.017 | — | 1.373 | 932 | `beta_16` | no |
| urinary | testosterone | men | 1507 | +0.017 | — | **1.621** | 271 | `beta_22` | no |

Intervals are deliberately omitted for the models that failed: an interval is the thing you are
not entitled to read off a sampler that did not converge.

**Every one of the five reportable intervals contains zero.** M4 produces no reportable interval
excluding zero in any cell of the grid.

Two patterns, both stated as description rather than explanation:

- **Mixture width.** The urinary models carry 16 exposures and 1 of 9 is reportable; the serum
  models carry 4 and 4 of 9 are.
- **Outcome.** Testosterone gives 3 of 6, SHBG 2 of 6, **estradiol 0 of 6**. Estradiol is also the
  outcome with the worst detection-limit problem in this data (C16), which is consistent with the
  sampler having little to work with, but this analysis does not establish that as the cause.

## What was withdrawn

The Phase 5 report previously said "two intervals exclude zero" and listed both.

| | Published (1 chain, 10,000) | Now (4 chains, 20,000) | Verdict |
|---|---|---|---|
| serum PFAS → estradiol, premenopausal | −0.302 (−0.493 to −0.112) | −0.347 (−0.598 to −0.095) | **not reportable**: R̂ 1.164, **ESS 53** |
| urinary → estradiol, postmenopausal | −0.107 (−0.204 to −0.010) | −0.110 (−0.224 to **+0.003**) | **not reportable**: R̂ 1.104; and the interval no longer excludes zero |

The second one is the plainer of the two: with the pre-registered number of iterations the
interval crosses zero on its own, before any diagnostic is applied.

The first is the more interesting. It is **the only interval in the whole grid that excludes
zero**, and it belongs to the worst-mixed model in it: the PFOA bandwidth has **53 effective
draws out of the 40,000 retained**, and R̂ reaches 1.164. In fairness to the superseded
diagnostic, it flagged this model too: its half-gap of 1.25 SD was the largest of the 18. It was
published anyway, with the gap quoted beside it as a caveat. That is the practice this rule
replaces — not a missing number, but a number that was reported and then not acted on.

A third claim went with them. The report said that in the urinary testosterone model for men
**all 16 chemicals had a posterior inclusion probability above 0.5, the lowest being 0.83**,
and drew the conclusion that the model "is not selecting anything, it is keeping everything".
With four chains and the pre-registered 10,000-iteration burn-in, that model's PIPs run from
**0.13 to 0.30, with none above 0.5**. The direction of the claim inverts. Both readings come
from a model with R̂ 1.621, so neither is reportable, and the lesson is the narrow one: a
posterior inclusion probability from a sampler that has not converged is not a variable-selection
result.

## Was the superseded diagnostic good enough after all?

It carried real signal — its rank correlation with split R̂ across the 18 models is **+0.65** — but
not enough to gate on, for two specific reasons.

**It disagrees where it matters.** `serum / SHBG / men` has the 7th-smallest half-gap of the 18
(0.086, which reads as comfortable) and the 2nd-worst R̂ (1.373). `urinary / SHBG /
postmenopausal` has the 3rd-smallest (0.071) and passes on R̂ at 1.017 — and still fails, on an
effective sample size of 365, which the old diagnostic had no way to express at all.

**It could only see one number.** The half-gap was computed on the reported contrast. Among the 13
failing models, the worst-mixing parameter is an **exposure selection indicator in 6**, a
**covariate coefficient in 3**, an **exposure bandwidth in 2** and the **kernel scaling in 2** —
never the contrast itself. The diagnostic was measuring the one quantity that was behaving.

Both diagnostics are kept in `data/results/m4_bkmr.csv` (`converge_gap_sd` alongside `rhat_max`
and `ess_min`) so the comparison stays checkable rather than resting on this paragraph. A test in
`r/test_models.R` asserts that on the synthetic fixture — 200 iterations, far too short on purpose
— R̂ is above 2 while the superseded gap is still below 1. If that test ever fails, the old
diagnostic was good enough and this change was unnecessary.

## A monitored parameter that monitored nothing

Found while writing this appendix, and worth recording because the mechanism is general.

The monitored list included `h_mean`, the mean of the fitted exposure-response surface, under a
comment saying it was "the fitted surface's own level: what the reported contrast is built from".
It was not. `bkmr::kmbayes` takes an `est.h` argument that **defaults to `FALSE`**, and this
model's call never set it. With `est.h = FALSE` the package leaves `h.hat` at its initial value —
1 in the first row, 0 in every row after — so inside the post-burn-in window its variance is
exactly zero. Reproduced directly on a 60-row synthetic model: variance of `rowMeans(h.hat)` over
the post-burn-in window is `0` with `est.h = FALSE` and `0.0148` with `est.h = TRUE`.

The gate was not fooled, because a parameter with no variation has no R̂ and is excluded from the
limits rather than passed or failed by them. It was *reported*: every one of the 18 models carried
`parameters_constant = 1`. Nobody read the column. That is the actual failure — the information
was emitted and not surfaced — and it is fixed in three places:

- `h_mean` is removed, with the reason in the code. Under the Gaussian predictive process the
  surface is integrated out of the likelihood rather than sampled, so there is no h chain to
  diagnose; what constrains the surface is the kernel scaling, the bandwidths and the selection
  indicators, which are all monitored.
- `parameters_monitored` and `parameters_constant` now appear in
  [`docs/evidence/phase5.json`](evidence/phase5.json), so a dead parameter is visible in the
  evidence file and not only in a CSV column. Anything other than zero there is a defect in the
  instrumentation.
- `r/test_models.R` asserts that every continuously-valued monitored parameter actually varies.
  Selection indicators are exempt, because a `delta` legitimately sticks at 0 or 1 through a short
  run; everything else must move.

Removing a constant cannot change a verdict, because constants were already excluded before R̂ and
ESS were taken — so the table above is unaffected. Monitoring the surface properly, by setting
`est.h = TRUE`, is a real improvement rather than a correction, and it is not done here: it
allocates a 20,000 × n matrix per chain and adds a full reconstruction of h to every iteration.
It is listed in [docs/next_study.md](next_study.md).

## What this cost, and the bug that made it cost more

The first full run reported **9.17 hours** for 18 models × 4 chains on 6 workers. That number is
wall time, not compute: `pmset -g log` records the lid closing at 15:00:57 and the machine asleep
for **68.9 minutes** before a full wake at 16:10:01, so the sampling was actually running for
about **8.0 hours**. Either figure is too long, and the reason is the same.

`mclapply` defaults to `mc.preschedule = TRUE`, which splits the job list into one fixed block per
worker **before it knows what anything costs**. A urinary model carries 16 exposures against a
serum model's 4, on up to four times the sample. The workers that drew serum blocks finished early
and exited; a single worker owned the urinary block and fitted those models in series, four chains
each. For the last stretch of a nine-hour run, one core was busy and five were idle — measured at
the time: one live process at 410% CPU with a load average of 26 on a 12-core machine.

Measured per-chain wall times in that run: median **21.0 min**, maximum **58.4 min**, against the
benchmark's **18 min for the slowest model run alone**. The median chain in the run was slower
than the slowest model was on its own, because six forks were competing for the same threaded
BLAS.

Two things followed. The first was fixed, the second was not, and the measurement showed that
fixing the first without the second makes the run **slower**.

- **Dispatch.** Models are now dispatched one at a time (`mc.preschedule = FALSE`) in descending
  order of estimated cost, so a free worker takes the next pending model and the cheap models fill
  the tail. Longest-processing-time-first has a makespan within 4/3 of optimal; prescheduling has
  no such bound. Because the dispatch order is a scheduling decision and must not reach the output
  files, the results are put back into the grid's order before anything is written — by
  `undo_dispatch` in `r/common.R`, which is a named function with five tests rather than inline
  indexing, since applying the permutation instead of inverting it scrambles every row silently.
- **Thread oversubscription.** Not addressed. Each fork's BLAS multithreads, so six forks ask for
  roughly 24 threads on 12 logical cores.

### The dispatch fix made it slower, and the measurement is the point

| | Run 1 (static blocks) | Run 3 (cost-ordered dispatch) |
|---|---:|---:|
| Wall time, as the script reports it | 9.17 h | 11.15 h |
| Machine asleep inside that window (`pmset -g log`) | 1.15 h | 1.49 h |
| **Awake** | **8.02 h** | **9.66 h** |

It did fix what it was aimed at. The per-model completion stamps the runner now prints show the
**last six models finishing within 11 minutes of each other, and the last two within 36 seconds**,
where run 1 ended with one worker at 410% CPU and five idle.

What it broke is larger than what it fixed. Dispatching the expensive models first puts all six
workers on a 16-exposure urinary model simultaneously, and in that state a single model took
**5.1 to 9.7 hours** against the **1.2 hours** the benchmark measures for the same model fitted
alone. Static blocks had mixed heavy models with cheap ones, so fewer heavy models ever competed
for the BLAS at the same time. The better schedule lost to the thread oversubscription underneath
it — which is why capping threads per fork is not the separate nicety the paragraph above makes it
sound like, but a **prerequisite** for this change paying off. That is the experiment to run next,
and it is a short one: time one urinary model alone, then with six concurrent forks, with and
without a thread cap.

Neither number above is clean. Both runs were on battery on a laptop that slept 5 and 19 times
respectively; the sleep is subtracted from the logs, but throttling and dark-wake time are not
separable, and nothing here was measured on an idle machine on mains power. The direction is too
large to be noise. The magnitude should not be quoted.

**What is clean is that none of this moved a result.** The run that introduced the new dispatch
reproduced the previous run's exposure-response curves and PIPs **byte for byte**, and of the 24
columns in `m4_bkmr.csv` the only two that changed were `parameters_monitored` (58→57 urinary,
32→31 serum) and `parameters_constant` (1→0) — the dead parameter below. Every estimate, interval,
R̂, ESS, worst-parameter name and verdict is identical to the digit.

### And then it died on a file open

The run that confirmed those diagnostics fitted all 18 models and wrote none of them. It had been
going 10h36m — again not a measure of compute, because the machine slept partway through — and on
wake the `open()` behind one of the four closing `write.csv` calls returned `EINTR`, which R
reports as `cannot open the connection` and does not retry. A finished run was thrown away by a
failed file open, after every model had already been fitted. Two guards, because the sampling is
the expensive part and nothing downstream of it was protected:

- **The write is retried.** `write_results` in `r/common.R` treats a failed open as "try again"
  rather than as fatal, and writes through a sibling temporary file which it then renames, so a
  reader never sees half a file and a failure leaves the previous results in place. Four checks in
  `r/test_helpers.R` cover it, including one that makes the first two writes fail and one that
  confirms a write which never succeeds leaves neither a file nor a fragment.
- **The sampling is checkpointed.** Everything after `mclapply` returns is formatting, so the
  fitted summaries now go to `data/results/m4_bkmr_fits.rds` the moment the sampling finishes, and
  `BKMR_REBUILD=1` turns that file back into the four CSVs in under a second without refitting
  anything. `r/test_models.R` checks that the rebuild reproduces all four files byte for byte and
  that it does not refit. The checkpoint is a crash guard and not a result: it lives under `data/`,
  which is not in the repository, and `scripts/reproducibility.py` deliberately does not hash it.

The lesson is not about `EINTR`. It is that a nine-hour computation was writing its only copy of
its own output through four unguarded calls at the very end, and nobody had asked what happens if
one of them fails.

## What this appendix does not establish

- **Not that the five reportable models are right.** R̂ and ESS say the sampler explored its
  posterior, not that the model is correct. BKMR here takes no survey weights and no multiplicity
  correction; the plan records both as limitations and M1 carries the design-based inference.
- **Not that the 13 failing models would have found something.** A longer run might converge on an
  interval containing zero just as easily. The honest statement is that this analysis does not
  know what those models would say.
- **Not that 20,000 iterations is enough.** It is the pre-registered number, and 13 of 18 models
  fail at it. Choosing a longer run *because* the short one failed would be fitting the computation
  to the answer, so the length stays where the plan put it and the failures are reported as
  failures. What a future study should pre-register instead is in
  [docs/next_study.md](next_study.md).
