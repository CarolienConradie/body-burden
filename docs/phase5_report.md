# Phase 5: does measured exposure track with hormones?

**Status:** complete — M1, M2, M3, M4, the sensitivity analyses, the thyroid arm and the
sunscreen deep-dive. **Date:** 2026-09-25.
**Evidence:** [`evidence/phase5.json`](evidence/phase5.json), written by
`scripts/phase5_report.py` from the CSVs in `data/results/`. Every number below comes from it.

> **This is research and education, not medical advice.** Nothing here says a product, an
> ingredient or a chemical harmed anyone. These are cross-sectional associations in a national
> survey: exposure and hormones are measured at the same moment, so neither can be shown to cause
> the other, and a single spot urine sample is a poor measure of long-run exposure.

![Every pre-registered estimate with its confidence interval, sorted by effect size; almost all
intervals cross zero](figures/m1-intervals.png)

## The short answer

**Mostly nothing.** Across 180 pre-registered single-chemical estimates (3 hormones × 3 strata ×
20 exposures), **none** survives correction for multiple testing. Ten are nominally significant
at p < 0.05. Refitting the whole grid 200 times with the exposure–outcome link broken puts the
median at **11, with 90% of runs between 5 and 17** ([how](#can-this-analysis-find-anything-and-is-9-expected-by-chance-true)),
so ten is squarely what noise produces here — and under that same null this design throws up a
surviving association **about half the time**, where the real data produced none. The smallest
q-value in the whole grid is **0.22**.

That is the finding, not a failure to find one. It was pre-registered as a possible answer
(`docs/analysis_plan.md` §13), and the pipeline that produced it passes eight known-answer checks
that would have caught a broken survey design.

**How big a null?** In men's urinary models the median estimate could have detected a **3.2%
difference per doubling** of exposure and did not, so an effect much above that would probably
have shown up. In the serum PFAS arm in women the median detectable effect is about **19%**, so
those estimates leave almost everything possible. The
[detectable-effect analysis](#what-could-this-study-have-found) gives the bound for every cell;
it is what separates an informative null from an uninformative one.

Three things did stand out, and all three are qualified:

| What | Estimate | Why it is not a headline |
|---|---|---|
| Urinary mixture vs estradiol, postmenopausal women — two mixture methods agree | qgcomp −14.6% (−26.0 to −1.4), WQS −11.8% (−18.7 to −4.3) | Estradiol is below the LOD for 23% of this stratum (C16); neither method can use the survey design properly; M1 puts nothing in this cell near significance; BKMR pointed the same way but fails its convergence diagnostics and is withdrawn ([appendix](convergence.md)) |
| Propylparaben vs total T3, women, 2011-12 | −0.96% per doubling (−1.48 to −0.44), **q = 0.029** | Survives correction, but the effect is about 1% per doubling; 1 of 240 estimates; one cycle only |
| PFOA vs estradiol in men, 2013-14 surplus serum (S8) | +4.1% per doubling (+1.5 to +6.8), **q = 0.008** | A sensitivity analysis on a different subsample; the primary 2015-16 PFOA estimate does not agree |

## What was analysed

| Arm | Cycles | n | Design df |
|---|---|---|---|
| Hormones, urinary exposures | 2013-16 pooled | 3,179 | 30 |
| Hormones, serum PFAS | 2015-16 | 1,537 | 15 |
| Thyroid | 2011-12 | 1,328 | 17 |
| Sunscreen deep-dive (BP-3, ages 6+) | 2013-16 | 5,194 | 30 |

Adults 20+, with a sex-hormone measurement and a subsample-B weight, excluding pregnancy,
breastfeeding and sex-hormone medication. Strata: men (1,552), premenopausal (633),
postmenopausal (773). Women whose menopausal status can't be determined (221) are held out of the
primary models and moved into each stratum in turn in sensitivity S6.

## Order of operations, which is the point

The detection rule ran **before** any outcome model, and its output is committed:
[`evidence/exposure_detection.json`](evidence/exposure_detection.json).

- **Urinary:** 16 analytes detected in ≥ 70% and modelled continuously; BPF (55.6%) and
  ethylparaben (49.8%) as detected-vs-not; butylparaben (28.9%) descriptive only.
- **Serum:** PFOS, PFOA, PFNA, PFHxS continuous; PFDA (68.7%) and PFUnDA (41.2%) binary.
- Triclosan landed at 70.55%, just inside the continuous tier. That borderline is recorded (C15)
  rather than quietly resolved.

Everything decided after the plan was written is in
[`analysis_plan_deviations.md`](analysis_plan_deviations.md): 10 deviations (one amended) and 18
clarifications, each dated, with what was decided and what it costs.

## The models

**M1, single chemical, design-based** (`data/results/m1_single.csv`, 300 estimates including
secondary outcomes). Survey-weighted linear models, ln outcomes, reported as % difference per
doubling of exposure. Benjamini-Hochberg within each (outcome, stratum).

- 180 primary estimates, **0 survive**, 10 nominally significant vs 9 expected by chance.
- The covariate set costs 23-26 parameters against 30 design degrees of freedom (15 for the
  single-cycle serum arm), which is the subject of deviation 8. Both the design and residual df
  are reported for every estimate.

**M3, quantile g-computation** (`data/results/m3_qgcomp.csv`, 18 models). The whole mixture moved
up one quartile together.

- 1 of 18 nominally significant, **0 survive** correction.
- The one nominal result (postmenopausal estradiol, above) has a non-linearity test of p = 0.12,
  so a straight-line mixture term is not obviously wrong there.

**M2, weighted quantile sum** (`data/results/m2_wqs.csv`, 36 fits: 2 mixtures × 3 outcomes × 3
strata × 2 directions). Deviation 9 and its amendment cut the repeated holdouts from 100 to 10 on
measured runtime; C18 records why the first run was discarded and why the p-value here is a
clearly-named `p_value_holdout` derived from the across-holdout distribution rather than anything
gWQS reports.

Four fits have q < 0.05, and **three facts have to travel with that number**:

- **The correction barely corrects.** Benjamini-Hochberg is applied within each (outcome,
  stratum, direction) family, and every one of those families holds exactly **two** tests
  (urinary and serum). A q-value from a family of two is close to its p-value. These are nominal
  results wearing a q.
- **Half the fits point the wrong way.** A WQS index is constrained to a direction when its
  weights are built, but the reported model is then fitted on the held-out rows *without* that
  constraint, so its estimate can come back with the opposite sign — which is evidence against the
  constrained direction. That happened in **18 of 36 fits**, exactly half. A mixture with a real
  and consistent direction does not behave like that.
- **The intervals are not design-based.** They are percentiles of the index across 10 holdouts,
  with no clustering or stratification. M1 carries the design-based inference.

**Where M2 does converge with the others.** For the **urinary mixture against estradiol in
postmenopausal women**, both directions come back negative (−11.8%, −18.7 to −4.3 for the
negatively-constrained index; −6.8% for the positively-constrained one) and M3 gives −14.6%. M4
pointed the same way at −0.107 SD, and M2 and M4 both put **bisphenol S** at the top of the
mixture (WQS weight 0.15, BKMR PIP 0.49), while M3 puts 2,4-dichlorophenol first.

**M4 has since been withdrawn from this comparison.** That model fails its convergence
diagnostics (R̂ 1.104) and with the pre-registered number of iterations its interval no longer
excludes zero; see the [convergence appendix](convergence.md). So this is two methods agreeing,
not three, and the agreement on bisphenol S rests on M2 alone.

That is still the strongest mixture signal in the analysis, and it does not clear the bar. The
design-based single-chemical models put nothing in that cell near significance after correction,
estradiol is below the detection limit for **23% of that stratum** (C16), and both methods that
agree are ones that cannot use the survey design properly. It is a lead for a study built to
answer it, not a finding from this one.

**M4, Bayesian kernel machine regression** (`data/results/m4_bkmr.csv`, 18 models; 4 chains of
20,000 iterations with 10,000 burn-in — the length the plan pre-registered — and deviation 10's
Gaussian predictive process with 50 knots). The estimate is the change in the **standardised** ln
outcome when every exposure moves together from its median to its 75th percentile, so it is in
standard deviations, not per cent. BKMR takes no survey weights and no multiplicity correction, so
an interval excluding zero here is weaker evidence than the same thing in M1.

**5 of the 18 models are reportable. 13 are not.** A model is reportable only if every monitored
parameter — the residual variance, the kernel scaling, every covariate coefficient, every exposure
bandwidth and every selection indicator — has split R̂ < 1.05 and an effective sample size of at
least 400 across the four chains. The 13 that fail are listed with their diagnostics in the
[convergence appendix](convergence.md), and their estimates are not quoted here or anywhere else.

| Mixture | Outcome | Stratum | n | Estimate (SD) | 95% interval | R̂ | ESS |
|---|---|---|---:|---:|---|---:|---:|
| serum | SHBG | postmenopausal | 357 | −0.052 | −0.132 to +0.028 | 1.004 | 1407 |
| serum | testosterone | men | 734 | −0.005 | −0.053 to +0.044 | 1.005 | 1721 |
| serum | testosterone | postmenopausal | 364 | +0.004 | −0.098 to +0.106 | 1.006 | 955 |
| urinary | SHBG | men | 1368 | +0.048 | −0.010 to +0.107 | 1.011 | 557 |
| serum | testosterone | premenopausal | 305 | +0.016 | −0.101 to +0.133 | 1.012 | 1077 |

**Every reportable interval contains zero.** M4 finds nothing in any cell of the grid that it is
entitled to report.

This replaced an earlier single chain of 10,000 iterations judged by comparing its two halves, and
the change withdrew both intervals M4 previously reported, including one of the two the earlier
version of this report listed as excluding zero. Three points are worth carrying forward from the
appendix:

- **One chain cannot tell you it reached the right place, only that it stayed where it went.** The
  superseded diagnostic also had no effective-sample-size component, and it was computed on the
  reported contrast alone — which in all 13 failing models is not the parameter that failed.
- **The only interval in the grid that excludes zero belongs to the worst-mixed model in it.**
  Serum PFAS against estradiol in premenopausal women gives −0.347 (−0.598 to −0.095), and its
  worst-mixing parameter — the PFOA bandwidth — has **53 effective draws out of the 40,000
  retained**, with R̂ 1.164. The gate is on every parameter, not on the estimate alone, which
  is the point. It is not reportable.
- **Posterior inclusion probabilities from a non-converged model are not a selection result.** The
  men / testosterone / urinary model was previously reported as keeping everything, with all 16
  PIPs above 0.5 and the lowest at 0.83. With four chains and the pre-registered burn-in its PIPs
  run from 0.13 to 0.30 with none above 0.5. The claim inverts, and R̂ for that model is 1.621, so
  neither reading can be used.

**Where the methods agree.** The one place two methods point the same way is **PFAS and
estradiol in premenopausal women**: M1 gives PFNA −13.1% per doubling (p = 0.014, **q = 0.215**)
and M3's serum mixture gives −11.9% per quartile step (p = 0.065). M4 pointed the same way with
PIP 0.95 on PFOA, and it is the only model in the BKMR grid whose interval excludes zero — with
R̂ 1.164 and a parameter down to 53 effective draws, which is why it is not reportable and is
not counted here
([convergence appendix](convergence.md)). None of it survives multiple-testing correction in the
design-based analysis, the
stratum has 304 people, and the 2013–14 surplus-serum PFOA result in *men* points the other way.
It is the most interesting thing in this analysis and it is still not a finding — and the
[detectable-effect analysis](#what-could-this-study-have-found) is blunter than that: at 304
people this cell could only have detected about a 19% difference per doubling, so it was never
in a position to answer the question either way.

### Do the mixture methods agree?

The plan asks for them to be compared on direction, magnitude and top-weighted chemicals, with
disagreement reported rather than resolved — the full table is in
[`method_comparison.md`](method_comparison.md), generated from the result files.

qgcomp and BKMR **agree on direction in 14 of 18 cells**. All four disagreements are in men, all
four have a qgcomp estimate smaller than 5%, and three of the four sit on a BKMR fit already
flagged as weak. Two methods straddling zero will disagree about which side of it they are on;
that is what these four are, and no method is promoted to break the tie.

## Can this analysis find anything, and is "9 expected by chance" true?

**Post-hoc addendum, not a pre-registered result.** `r/controls.R` and `r/permute.R`, with
`data/results/controls.json` and `data/results/permutation_summary.csv`.

A null rests on two things nobody had checked: that the estimation path can find a real
association when one is there, and that its p-values mean what they say.

### The path can find something

`r/validate.R` already checks the data and the design against biology nobody disputes. It does
not exercise the path M1 runs — `model_formula()`, the pre-registered covariate set, the log2
exposure scale, `percent_difference()` and the design degrees of freedom. So serum cotinine is
promoted from covariate to exposure and sent through exactly that path.

**Cotinine against total testosterone in men: +0.91% per doubling (+0.35 to +1.47), p = 0.0023.**
Positive and significant, which is the direction replicated in these very cycles (*Scientific
Reports* 2024, NHANES 2011–16, n = 7,797). The criterion was stated before the model ran, and it
is the only one: smoking and SHBG is reported alongside (+0.79% in men) **without** a pass/fail,
because that literature is inconsistent and asserting a direction would be inventing a known
answer. A sham exposure with no relationship to anything comes back null in all three outcomes.

The direction is what is being checked, not the size. The published coefficient is on a different
scale and a different covariate set; claiming the magnitudes agree would be reading more into it
than the comparison supports.

### The p-values are close to honest, and the correction is weaker than it looks

The report has been saying 10 of 180 estimates are nominally significant "against 9 expected by
chance". That 9 is 180 × 0.05 — arithmetic that assumes 180 independent, perfectly calibrated
tests. `r/permute.R` measures it instead: break the exposure–outcome link, refit all 180
estimates, 200 times.

**How the null is built matters, and the obvious way is wrong.** Shuffling exposures between
people breaks the exposure–outcome link *and* the exposure–covariate link. Urinary exposures are
strongly tied to creatinine and to age and BMI, so a shuffled exposure is a cleaner predictor than
a real one, and the grid comes back with a **10.6%** nominal hit rate — twice what it should be.
It also moves the design itself: shuffling changes which rows are complete cases, and the serum
arm's design degrees of freedom wander between 7 and 15 instead of staying at 15. Both are
artefacts of the scheme, not faults in the analysis. Freedman–Lane shuffles only the part of the
outcome the covariates do not explain and never touches the exposure, so the design holds still.
Both schemes are run at 200 permutations; the second is the one to read.

| Under Freedman–Lane, 200 permutations | Nominal hit rate | Should be |
|---|---|---|
| Urinary, men | **5.2%** | 5% |
| Urinary, premenopausal | 6.1% | 5% |
| Serum, men | 6.1% | 5% |
| Serum, premenopausal | 6.5% | 5% |
| Urinary, postmenopausal | 6.9% | 5% |
| Serum, postmenopausal | 7.0% | 5% |
| **Whole grid** | **6.2%** | 5% |

So the inference is close to calibrated and mildly anti-conservative — about 1.2× overall, and
exact in the best-powered cell. That is deviation 8's cost, measured rather than asserted, and it
is small.

**"9 expected by chance" is very nearly right.** Under the null this grid produces a median of
**11** nominally significant estimates, 90% of runs falling between 5 and 17. The observed 10 sits
in the middle of that. It is not a near-miss that failed to clear a bar; it is what noise looks
like here.

**The surprise is what the correction does not do.** Benjamini–Hochberg is applied within each
(outcome, stratum) family, as pre-registered, so there are **nine separate families of twenty**.
Under the complete null, 7.4% of families throw up at least one survivor, and across nine families
that means **52% of permutations produce a survivor somewhere in the grid** (50% is what 7.4%
across nine families predicts, so the arithmetic closes). These figures are read from
[`phase5.json`](evidence/phase5.json) under `calibration`.

In other words: if nothing whatever were going on, this design would still report a surviving
association about half the time. **It reported none.** "0 of 180 survive correction" is a stronger
statement than it sounds, not a marginal one — and it is the same weakness already noted for WQS
(C19), where the families hold two tests each, now quantified for the primary grid.

## What could this study have found?

**Post-hoc addendum, not a pre-registered result**
([why](analysis_plan_deviations.md#addendum-what-this-study-could-have-detected-post-hoc-2026-11-23)).
`data/results/mde.csv`, written by `r/mde.R` from the standard errors the models already
reported. It fits nothing.

A null only means something if the study could have found the effect it is ruling out. For every
primary estimate this is the smallest effect that model would have rejected 80% of the time, at
the Benjamini-Hochberg rung an estimate faces when nothing else in its family of 20 is
significant (α = 0.0025).

![Observed effects against the effect each model could have detected, and the median detectable
effect per stratum](figures/detectable-effects.png)

| Arm | n | Median detectable effect, per doubling | What the null says |
|---|---|---|---|
| Urinary, men | ~1,500 | **3.2%** | An effect much above 3% would probably have shown up |
| Urinary, postmenopausal | ~730 | 6.8% | Moderate effects would probably have shown up |
| Serum PFAS, men | ~734 | 7.5% | Moderate effects would probably have shown up |
| Urinary, premenopausal | ~615 | 7.9% | Moderate effects would probably have shown up |
| Serum PFAS, postmenopausal | ~357 | 18.3% | Leaves almost everything possible |
| Serum PFAS, premenopausal | ~295 | **18.9%** | Leaves almost everything possible |

Each figure is the median across that cell's estimates; the per-estimate values are in
`data/results/mde.csv`. "Would probably have shown up" means exactly 80% of the time — one effect
in five that size would still have been missed.

Two things follow, and they point in opposite directions.

**The urinary null is a real result.** In men, with 1,500 people and sixteen continuously
modelled chemicals, the typical model could have detected a 3% difference per doubling of exposure
and did not. For phthalates and testosterone — the hypothesis with the most prior literature
behind it (H1) — that is a meaningful upper bound, not an absence of information.

**The serum PFAS null in women is not a result at all.** At 295-357 people the detectable effect
is about 19% per doubling, which is larger than most effects anyone has reported for these
chemicals. Those 60 estimates are consistent with a substantial effect and with no effect alike.
The report has been calling PFAS and estradiol in premenopausal women "the most interesting thing
in this analysis"; the honest version is that it is the cell least able to answer the question.

**No estimate was ever in range.** Not one of the 180 was large enough that its own model would
have found it 80% of the time. The largest, PFNA against estradiol in premenopausal women
(-13.1%), sits below even that cell's bare significance threshold of 20.1%: the model had **17%
power** to detect an effect of the size it reported. Nominal significance in these cells would
have been luck, which is consistent with 10 nominal hits against 9 expected by chance.

**The one real survivor checks out.** Across both arms, 660 estimates, exactly one is large enough
that its model was powered to find it: propylparaben against total T3 in women, antibody-positive
participants kept (0.80% per doubling against a 0.73% threshold, q = 0.002). It is also the only
association that survived correction. The analysis that says what could be detected and the
analysis that says what was detected agree on the same single row, which is a check on both.

**What this costs.** These thresholds use the design degrees of freedom, like every p-value and
interval here (deviation 8), which is anti-conservative — so the true detectable effects are
slightly larger than the table says. The addendum is generous to the null, not harsh on it.

## Does the null hold up? Sensitivity analyses

`data/results/sensitivity_summary.csv`. Each analysis changes one thing and re-fits all 180
estimates.

| # | Change | Median absolute shift | Estimates surviving BH |
|---|---|---|---|
| S1 | Drop BMI | 0.40 pp | 0 |
| S2 | Below-LOD multiple imputation (20 draws) | 0.02 pp | 0 |
| S3 | Creatinine-standardised exposures | 0.05 pp | 0 |
| S4 | Covariate-adjusted standardisation | 0.05 pp | 0 |
| S5 | Drop implausible creatinine | 0.07 pp | 0 |
| S6 | Unknown-status women into each stratum | 0.00 pp | 0 |
| S9 | **Unweighted** | 0.58 pp | **2** |
| S10 | Morning session only (testosterone) | 0.86 pp | 0 |
| S11 | Lean covariates (positive residual df) | 0.09 pp | 0 |

Two things worth saying plainly:

1. **The null is robust.** Nine of ten variants leave it exactly where it was.
2. **Dropping the survey weights manufactures findings.** S9 is the only variant that produces
   anything surviving correction — BP-3 vs estradiol in men, and BPS vs estradiol in
   postmenopausal women. That is a demonstration of why the weights matter, not a discovery.

## Thyroid arm (Q4)

`data/results/thyroid.csv`, 480 estimates (240 primary, 240 in sensitivity S7 which keeps
antibody-positive participants). One association survives correction in both:

- **Propylparaben vs total T3 in women:** −0.96% per doubling (−1.48 to −0.44), q = 0.029; with
  antibody-positive participants kept, −0.80% (−1.13 to −0.47), q = 0.002, n = 690.

It is consistent across that sensitivity and the direction matches published thyroid-disruption
hypotheses for parabens. It is also about **one percent per doubling of exposure**, from one
cycle, out of 240 estimates. It is worth another look, and it is not evidence that parabens
disturb anyone's thyroid.

## Sunscreen deep-dive (Q3)

`data/results/sunscreen_bp3.csv`. Survey-weighted percentiles of urinary benzophenone-3 for
5,194 participants aged 6+, in ng/mL and µg/g creatinine, by sex, age, race and Hispanic origin,
and season.

![Urinary benzophenone-3 by population percentile, on a log scale, spanning three orders of
magnitude](figures/sunscreen-bp3.png)

| Percentile | BP-3 (ng/mL) | 95% CI |
|---|---|---|
| P10 | 1.9 | 1.6 – 2.4 |
| P25 | 5.7 | 5.1 – 6.6 |
| P50 | 18.3 | 16.2 – 21.0 |
| P75 | 75.5 | 63.9 – 94.0 |
| P90 | 384.9 | 290.9 – 483.3 |
| P95 | 1120.0 | 856.6 – 1339.6 |

The distribution spans nearly three orders of magnitude: the top 5% carry roughly 60 times the
median. Women's median is 24.1 ng/mL against men's 14.7.

**The comparison everyone wants is not made, on purpose.** The FDA's 0.5 ng/mL figure is a
*plasma* concentration from a maximal-use trial. NHANES measures *total* (deconjugated) BP-3 in
spot urine under ordinary use. Converting one to the other needs a published human urine-plasma
relationship; the search for one is documented in C13 (Janjua 2004 and 2008, Frederiksen 2021),
and none of them provides it. So the honest answer is that **these data cannot be placed against
that threshold**, and the threshold is in any case a trigger for further toxicology testing, not
a safety limit.

## Does the pipeline work? Known-answer checks

`data/results/validation.json`, 8 checks, 0 failures. The point is to catch a broken weight or a
mis-parsed column before believing a null:

- Testosterone falls with age in men; SHBG falls with BMI in men (both negative, as required).
- Men's mean testosterone is 18× women's, and 424 ng/dL — inside the published adult male range.
- Weighted geometric means: SHBG 38.2 nmol/L in men, estradiol 18.9 pg/mL in women, BP-3 25.2
  ng/mL (2013-14) and 19.3 (2015-16).

These are range checks, not exact replications. The CDC Exposure Report publishes the geometric
means that would make this an exact test, but serves them through an interactive viewer with no
stable machine-readable URL, so the comparison stayed a range check rather than being faked.

## What this phase cost, honestly

- **Two pre-registered specifications turned out to be computationally impossible** on this
  machine (WQS at 43 hours, BKMR at 378 hours). Both were cut, both cuts are logged with the
  measurement that forced them, and both cuts weaken those models in the direction of finding
  nothing — which is the direction that flatters a null result. M1 and M3 carry the weight.
- **The pre-registered covariate set nearly exhausts the survey degrees of freedom** (deviation
  8). S11 shows the estimates barely move under a leaner set, so this is a cost in precision
  rather than a threat to the conclusion.
- **One genuine data bug was found late**: education codes 7 and 9 ("refused", "don't know") were
  being treated as education levels (C17). Three people, no material change, and the models were
  re-run.

## What I would do differently

- **Pre-register the degrees of freedom**, not just the covariates. A covariate list that looks
  modest on paper can exceed what a survey design can support, and that is discoverable before
  any data is touched.
- **Cost the models before pre-registering them.** A 20,000-iteration BKMR on 1,500 people is a
  different object from the same model on 300, and a five-minute benchmark would have caught it.
- **Treat "unknown" codes as data-quality work, not modelling work.** The education bug would have
  been caught by a contract that asserts covariate domains, which the raw layer has for exposures
  but not for demographics.
