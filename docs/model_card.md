# Model card

Two very different modelling jobs live in this project. The first maps messy ingredient text onto
chemical identifiers; the second estimates associations between measured chemical exposure and
hormones. They are documented together because they fail in different ways and neither should be
read using the other's assumptions.

---

# Part 1 — the ingredient entity-resolution matcher

## What it does

Takes an ingredient string as printed on a product label — in any of several languages, often
OCR-damaged — and returns either a chemical identifier (DTXSID) or one of five classes:
`undisclosed_mixture`, `botanical_extract`, `polymer_or_UVCB`, `non_chemical`, `unresolvable`. It
may also abstain.

**Input:** 332,120 ingredient mentions across 20,610 products with ingredient lists (105,370
products total), reducing to 61,211 distinct normalised strings.

## How it works

Five stages, each able to abstain, applied in order:

| Stage | Method | Held-out precision |
|---|---|---|
| exact | normalised string against CosIng names | **0.97** (0.94–0.99) |
| synonym | CosIng synonym index | 0.75 (wide CI, only 4 predictions) |
| fuzzy | rapidfuzz, score ≥ 85 with a margin of 2 over the runner-up | **0.74** (0.58–0.89) |
| embedding | paraphrase-multilingual-MiniLM-L12-v2, cosine ≥ 0.90, margin 0.02 | **0.40** (0.10–0.75) |
| PubChem lookup | disabled in the frozen configuration | — |

Thresholds were tuned on the 200-string dev split only.

## Evaluation

**The protocol is the point.** 500 strings were sampled *before the matcher existed*, stratified
by product frequency into head (top 1%), torso and tail; 200 for tuning and **300 sealed**. The
matcher was frozen by file hash before the seal was broken, and the held-out evaluation was run
**once**.

Held-out test results (n = 300, of which 212 resolvable; 2,000-resample bootstrap CIs):

| Metric | Per string | Mention-weighted |
|---|---|---|
| Overall precision | 0.90 (0.86–0.94) | **0.96** (0.94–0.98) |
| Overall recall | 0.90 (0.86–0.93) | **0.96** (0.94–0.98) |
| Abstention rate | 0.30 | 0.13 |
| False positives on unresolvable strings | 0.15 | 0.15 |

Mention-weighted numbers are higher because common strings ("aqua", "glycerin") are easy and rare
tail strings are hard. Both are reported because each answers a different question: per string is
"how good is the matcher", mention-weighted is "how good is the warehouse".

By stratum, cumulative recall after the exact stage is 0.98 for head strings, 0.71 for torso and
**0.32** for tail. The long tail is where this matcher is weak, and it is weak in a visible way.

## Known limitations

- **Fuzzy and embedding matches are unreliable** (0.74 and 0.40 precision). Every one of them is
  flagged `low` confidence in the marts. Of all mentions: 80.1% high confidence, 5.5% low, 14.4%
  unmatched.
- **15% of unresolvable strings still get a prediction.** "Parfum" hides a mixture; a botanical
  extract is not one chemical. The classes exist precisely so these are not silently forced onto
  a DTXSID, but the matcher still over-commits on roughly one in seven.
- **Identity bridges by CAS only.** A CosIng entry without a CAS number, or with one ToxCast does
  not use, is reported as *not tested* — never as inactive.
- **Labelling.** Drafts were produced with evidence links and then bulk-accepted by the project
  owner rather than adjudicated row by row (deviations 5 and 6), so the evaluation is not fully
  independent of the drafting process. This is logged, and it is the weakest part of the
  evaluation.

## Not suitable for

Regulatory use, safety assessment, or any decision about an individual product. A `low` confidence
match is a hint for a human, not a fact.

---

# Part 2 — the NHANES exposure–hormone models

## What they estimate

Cross-sectional associations between measured chemical exposure (urinary phenols, parabens,
phthalate metabolites; serum PFAS) and sex hormones (total testosterone, estradiol, SHBG) or
thyroid function, in US adults aged 20+.

**They do not estimate causal effects**, and nothing in the design supports a causal reading.

## Data

| Arm | Cycles | n | Design df |
|---|---|---|---|
| Hormones, urinary exposures | 2013–16 pooled | 3,179 | 30 |
| Hormones, serum PFAS | 2015–16 | 1,537 | 15 |
| Thyroid | 2011–12 | 1,328 | 17 |

Adults 20+, with a hormone measurement and a subsample-B weight, excluding pregnancy,
breastfeeding and sex-hormone medication use. Strata: men, premenopausal, postmenopausal; women
whose status cannot be determined are held out and moved in sensitivity S6.

## Specification

- **Outcomes** ln-transformed; results as % difference per doubling of exposure.
- **Exposures** enter continuously (ln) if detected in ≥ 70% of the sample, as detected-vs-not if
  30–70%, descriptive only below 30%. **These tiers were computed and committed before any
  outcome model ran** (`docs/evidence/exposure_detection.json`).
- **Covariates** fixed a priori: age and BMI splines, race/Hispanic origin, poverty-income ratio
  with a missing indicator, education, ln cotinine, exam session, exam season, cycle, and urinary
  creatinine for urinary exposures.
- **Survey design** throughout: strata, PSU, pooled subsample-B weights, subpopulation subsetting
  of the full design (not filtering the data).
- **Multiplicity:** Benjamini–Hochberg within each (outcome, stratum).
- **Four models:** M1 design-based single chemical; M2 WQS; M3 quantile g-computation; M4 BKMR.

## Performance and validation

There is no held-out accuracy to quote — these are estimators, not predictors. What can be
checked is whether the pipeline reproduces things that must be true, and eight such checks pass
(`data/results/validation.json`): testosterone falls with age in men, SHBG falls with BMI, men's
mean testosterone is 424 ng/dL and 18× women's, and weighted geometric means for SHBG, estradiol
and BP-3 land in published ranges.

These are **range checks, not exact replications**. CDC publishes the geometric means that would
make this exact but serves them through an interactive viewer with no stable data URL.

## Limitations that bound every estimate

- **One spot urine sample** for chemicals that clear in hours — substantial exposure
  misclassification, biasing toward the null.
- **Cross-sectional**: reverse causation is not excludable, especially for BMI-related pathways.
- **Degrees of freedom**: the pre-registered covariate set costs 23–26 parameters against 30
  design df (15 single-cycle), so `survey`'s residual df goes negative for the serum arm.
  Inference uses design df (deviation 8), which is the NHANES convention and is anti-conservative;
  sensitivity S11 shows a leaner covariate set barely moves the estimates.
- **M2 and M3 cannot use the full survey design** — sampling weights only, so their intervals
  ignore clustering. **M4 cannot use weights at all.** Design-based inference lives in M1.
- **M2 was cut for compute** (deviation 9): WQS to 10 repeated holdouts. The cut pushes toward
  finding nothing, so its null is weak evidence. M4's cut (deviation 10) has since been partly
  undone: the 50-knot predictive process stays, but the iterations are back at the pre-registered
  20,000 with 10,000 burn-in and four chains, because the 21-hours-per-model cost that justified
  halving them was measured before the predictive process was adopted and the real figure is
  0.30 h.
- **Most BKMR models do not converge: 5 of 18 are reportable.** The rule is split R̂ < 1.05 and an
  effective sample size of at least 400 on every monitored parameter across four chains. The
  worst is urinary mixture vs testosterone in men at **R̂ 1.621**; the lowest effective sample
  size is **53** (serum PFAS vs estradiol in premenopausal women), which is also the only model in
  the grid whose interval excludes zero and is the reason it cannot be reported. **Every one of
  the five reportable intervals contains zero.** This replaced a single chain judged by comparing
  its halves, and it withdrew both intervals M4 previously reported. BKMR also takes no survey
  weights and no multiplicity correction. Full table and diagnostics:
  [convergence appendix](convergence.md).
- **Estradiol is below the detection limit for 23% of postmenopausal women** (C16), which makes
  ln-scale estimates in that stratum fragile; sensitivity S2 re-fits with multiple imputation.
- **The multiplicity correction is weaker than its name.** Benjamini–Hochberg is applied within
  each (outcome, stratum) family, so there are nine families of twenty rather than one of 180.
  Refitting the grid 200 times under a Freedman–Lane null, 7.4% of families throw up a survivor,
  which across nine families means **a survivor somewhere in the grid in 52% of runs**. The
  analysis found none, so the null is stronger than "0 of 180" sounds — but a single surviving
  association in a grid corrected this way would have been weak evidence, which is the same
  caution C19 records for WQS.
- **The p-values are mildly anti-conservative.** Under the same null the nominal hit rate is 6.2%
  against 5% expected, and 5.2% in the best-powered cell. That is what deviation 8's design
  degrees of freedom cost, measured.
- **Half the grid is underpowered, and the halves are not interchangeable.** The smallest effect
  each model could detect 80% of the time, at its own correction threshold, ranges from **3.2% per
  doubling** (urinary, men, n ≈ 1,500) to **18.9%** (serum PFAS, premenopausal women, n ≈ 295).
  A null from the first is an upper bound; a null from the second leaves almost everything
  possible. No
  estimate in either arm was large enough that its own model was powered to find it. Quoting the
  overall "0 of 180" without this split overstates what the serum arm established — see the
  [post-hoc addendum](analysis_plan_deviations.md#addendum-what-this-study-could-have-detected-post-hoc-2026-11-23).

## Results, stated at the right strength

Across 180 pre-registered primary estimates, **none survives multiple-testing correction**; 10 are
nominally significant, against a permutation-measured median of 11 (90% of runs: 5 to 17), and the
smallest q-value is 0.22. None of the
180 was large enough that its own model would have detected it 80% of the time, so the nominal
hits are what chance looks like rather than signals that narrowly missed. Quantile
g-computation agrees (0 of 18). WQS puts 4 of 36 fits under q = 0.05, but each correction family
holds two tests and 18 of 36 fits point against the direction they were built for, so those are
nominal results (C19). The null is stable across nine of ten sensitivity analyses — the
exception being that **dropping the survey weights manufactures findings**, which is a lesson
about method, not a discovery about chemicals.

Two associations do survive within their own families: propylparaben vs total T3 in women
(q = 0.029, about 1% per doubling, one cycle, 1 of 240 estimates) and, in sensitivity S8 only,
2013–14 surplus-serum PFOA vs estradiol in men (q = 0.008) — while the 2015–16 primary PFOA
estimate does not agree. Both are leads, not conclusions.

## Intended use

Education, methods demonstration, and hypothesis generation. **Not** clinical advice, **not**
regulatory evidence, and **not** a basis for any individual's decision about a product.
