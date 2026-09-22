# Pre-registered analysis plan

**Version:** 1.0 · **Registered:** 2026-09-21, before any NHANES exposure or hormone value was
loaded · **Integrity:** the SHA-256 of this file is in [`analysis_plan.sha256`](analysis_plan.sha256).
Any later change goes in the deviations log (§14) with a date and a reason. The original text is
never edited silently.

> Research and education only, not medical advice. Cross-sectional associations in NHANES cannot
> show that a chemical causes a hormone change.

**What was seen before registering:** NHANES codebooks only. They show each variable's name,
label, codes, and the overall min–max range with a count. No distributions, cross-tabulations or
associations have been computed.

## 1. Questions

- **Q1 (primary).** Among US adults, are urinary concentrations of chemicals common in personal care
  products (phenols, parabens, phthalate metabolites) associated with serum total testosterone,
  estradiol and SHBG, alone and as a mixture?
- **Q2 (secondary).** Are serum PFAS associated with the same hormones?
- **Q3 (descriptive).** What does the US distribution of urinary benzophenone-3 (oxybenzone) look
  like, and what can and can't it say about the FDA's 0.5 ng/mL systemic-absorption threshold?
- **Q4 (secondary, exploratory).** In 2011–12, are the same chemical classes associated with thyroid
  function?
- **Q5 (data engineering).** How accurately can free-text ingredient strings be resolved to
  chemical identifiers, per matching stage?

## 2. Hypotheses

All tests are two-sided. Stated directions are expectations from prior literature and in-vitro
activity, not claims.

| ID | Hypothesis | Expected direction | Null |
|---|---|---|---|
| H1 | Σ DEHP metabolites, MnBP, MiBP and MBzP are associated with lower total testosterone in men | inverse | no association |
| H2 | The urinary personal-care mixture (Mixture A) is associated with total testosterone in men | inverse | mixture effect = 0 |
| H3 | Benzophenone-3 and parabens (ER agonists in ToxCast/CERAPP) are associated with estradiol or SHBG in women, by menopausal status | no prior direction | no association |
| H4 | Serum PFAS (Mixture B) are associated with total testosterone or SHBG | no prior direction | mixture effect = 0 |
| H5 | Thyroid arm: phthalates, phenols and PFAS are associated with TSH or free T4 | no prior direction | no association |

A result consistent with the null is reported as a finding with the same prominence as a
non-null one.

## 3. Data and population

- **Cycles:** NHANES 2013–14 (H) and 2015–16 (I), pooled. Thyroid arm: 2011–12 (G) only.
- **Analytic sample (Q1–Q3):** participants aged **≥ 20** in environmental **subsample B** with
  at least one hormone measured.
- **Exclusions**, applied as survey subpopulations, never by deleting rows before the design is
  built:
  1. Pregnant: `RIDEXPRG = 1` or `URXPREG = 1`.
  2. Currently breastfeeding: `RHD043 = 2`.
  3. Current use of sex-steroid-acting prescription drugs in the past 30 days (`RXQ_RX`,
     `RXDDRUG`), matched against a curated list in `seeds/sex_hormone_drugs.csv`: testosterone,
     estrogens, progestins, hormonal contraceptives, GnRH analogues, anti-androgens,
     5-α-reductase inhibitors, aromatase inhibitors, SERMs, spironolactone. The list is written
     before the join and cited.
  4. Missing on the exposure or outcome of the model in question (complete-case per model; missing
     counts reported).
- **Strata** (primary, analysed separately):
  - **Men** (`RIAGENDR = 1`)
  - **Premenopausal women:** `RHQ031 = 1` (regular periods in past 12 months) and `RHQ305 ≠ 1`
  - **Postmenopausal women:** `RHQ031 = 2` with `RHD043 ∈ {3 hysterectomy, 7 menopause}`, **or**
    `RHQ305 = 1` (both ovaries removed), **or** age ≥ 55 with menopausal status unknown
  - Women whose status can't be assigned by these rules are excluded from the women's strata and
    counted.
  - Hysterectomy with ovaries retained, under 55, and no periods: classified as *unknown*, and
    handled in sensitivity analysis S6.

Menstrual-cycle phase isn't recorded, so premenopausal estradiol will be noisy. This is a known
limitation that biases towards the null.

## 4. Outcomes

- **Primary:** ln total testosterone (`LBXTST`, ng/dL), ln estradiol (`LBXEST`, pg/mL), ln SHBG
  (`LBXSHBG`, nmol/L). Results are reported as % difference = (e^β − 1) × 100.
- **Secondary:** free androgen index = 100 × TT (nmol/L; ng/dL × 0.0347) / SHBG; TT/E2 ratio.
- **Below LOD:** NHANES LOD/√2 fill is kept for the primary analysis (see S2).
- **Thyroid arm:** ln TSH (`LBXTSH1`), free T4 (`LBXT4F`), total T4, free T3, total T3. Exclude
  thyroid medication users (levothyroxine, liothyronine, methimazole, propylthiouracil, from
  `RXQ_RX_G`) and antibody-positive participants (sensitivity S7 keeps them). Positive means TgAb
  (`LBXATG`) ≥ 4.0 IU/mL, the cut-point in the THYROD_G documentation, or TPOAb (`LBXTPO`)
  > 9 IU/mL. The TPOAb cut-off is the one used in earlier NHANES thyroid papers; NHANES
  documentation doesn't state one. It gets checked against the assay's package insert before the
  thyroid arm runs, and any change goes in the deviations log.

## 5. Exposures

- **Urinary (Mixture A, pooled 2013–16):** benzophenone-3, BPA, BPS, BPF, triclosan, methyl-,
  ethyl-, propyl- and butylparaben, 2,5- and 2,4-dichlorophenol; phthalate metabolites MEP, MnBP,
  MiBP, MBzP, MCPP, MCNP, MCOP, and **Σ DEHP** (molar sum of MEHP, MEHHP, MEOHP, MECPP, in
  µmol/L, using each metabolite's molecular weight).
- **Serum (Mixture B, 2015–16 only):** PFOA (n-PFOA + Sb-PFOA), PFOS (n-PFOS + Sm-PFOS), PFHxS,
  PFNA, PFDA, PFUnDA.
  *Decision 5:* 2013–14 PFOA and PFOS sit in a separate surplus-serum file with its own weight, so
  they're used only in sensitivity S8.
- **Detection rule** (applied to exposure data only, before any outcome model is fitted):
  - Detected in ≥ 70% of the analytic sample: continuous, ln-transformed, eligible for mixtures.
  - Detected in 30–70%: modelled as detected vs not, single-chemical only.
  - Detected in < 30%: descriptive only.
  - The resulting list is written to `docs/evidence/exposure_detection.json` before outcome models
    run.
- **Scale:** single-chemical estimates are given per doubling (log2 exposure).

## 6. Urinary dilution

- **Primary:** urine creatinine (`URXUCR`) as a separate covariate, ln-transformed, in every
  urinary model (Barr et al. 2005).
- **Sensitivity S3:** creatinine-standardised concentrations (µg/g).
- **Sensitivity S4:** covariate-adjusted standardisation (O'Brien et al. 2016).
- Samples with `URXUCR` < 10 or > 370 mg/dL are kept in the primary analysis and excluded in S5.

## 7. Covariates

Chosen a priori as confounders: age (natural cubic spline, 3 df), race and Hispanic origin
(`RIDRETH3`), poverty-income ratio (`INDFMPIR`, with a missing indicator), education (`DMDEDUC2`),
BMI (`BMXBMI`, spline 3 df), ln serum cotinine (`LBXCOT`), exam session (`PHDSESN`; testosterone
has a diurnal rhythm), exam season (`RIDEXMON`; relevant to sunscreen use), cycle, and urine
creatinine (urinary models). BMI may be partly a mediator, so sensitivity S1 drops it.

## 8. Survey design

- Design: strata `SDMVSTRA`, PSU `SDMVPSU`, weight = `WTSB2YR / 2` (pooled subsample B).
  Mixture B uses `WTSB2YR` for 2015–16 alone. The thyroid arm uses `WTSA2YR`.
- Subpopulations use `subset()` on the full design (R `survey`).
- Phase 2 checks structurally that EPHPP, PHTHTE and PFAS share subsample-B membership and weights.
  If they don't, the most restrictive subsample's weight is used and logged here.

## 9. Models

| # | Model | Tool | Weights | Output |
|---|---|---|---|---|
| M1 | Single chemical, one per exposure × outcome × stratum | `survey::svyglm` (Gaussian, ln outcome) | design-based | % difference per doubling, 95% CI |
| M2 | Weighted quantile sum, positive and negative directions fitted separately | `gWQS` (quartiles, 40/60 train/validation, 100 bootstraps, 100 repeated holdouts) | sampling weights (point estimate only) | mixture index β, 95% CI, chemical weights |
| M3 | Quantile g-computation | `qgcomp.glm.noboot` (linear), `qgcomp.glm.boot` (500 bootstraps, checks non-linearity) | sampling weights | ψ per quartile increase, 95% CI, weights |
| M4 | Bayesian kernel machine regression | `bkmr` (component-wise variable selection, 20,000 iterations, 10,000 burn-in, seed 20260921) | **not supported** (covariates include design variables; reported as a limitation) | PIPs, overall exposure-response, univariate and bivariate curves |

- Mixture exposures are exactly the ≥ 70%-detected chemicals from §5.
- M2–M4 are compared on direction, magnitude and top-weighted chemicals. Disagreement between
  methods is reported, not resolved by picking the most significant one.
- **Multiplicity:** M1 has 3 outcomes × 3 strata × k exposures. Every estimate gets a
  Benjamini–Hochberg q-value within each (outcome, stratum). Interpretation leans on effect sizes and
  CIs, not on p < 0.05.

## 10. Sunscreen deep-dive (Q3)

- Survey-weighted percentiles (P10, P25, P50, P75, P90, P95, with 95% CIs) of urinary BP-3 in
  ng/mL and µg/g creatinine, for all ages ≥ 6 in subsample B, by sex, age group, race and Hispanic
  origin, and season.
- **No direct comparison with 0.5 ng/mL.** That threshold is a *plasma* concentration under the
  FDA's maximal-use protocol, while NHANES measures *spot urine* under real-world use. A
  urine-to-plasma conversion is attempted **only if** a published human study reports a BP-3
  urine-plasma relationship. If one is found, it's cited, applied as a clearly labelled sensitivity
  analysis, and its assumptions stated. If none is found, the report says the comparison can't be
  made from these data.
- Context stated alongside the results: Matta et al. 2019 and 2020 show systemic absorption under
  maximal use, not harm. The threshold triggers further toxicology testing and is not a safety limit.

## 11. Sensitivity analyses

| ID | Change |
|---|---|
| S1 | Drop BMI |
| S2 | Below-LOD values: multiple imputation from a left-censored log-normal (20 imputations), in place of LOD/√2 |
| S3 | Creatinine-standardised exposures |
| S4 | Covariate-adjusted creatinine standardisation |
| S5 | Exclude urine creatinine < 10 or > 370 mg/dL |
| S6 | Premenopausal/postmenopausal definition: move hysterectomy-with-ovaries (unknown status) into each stratum in turn |
| S7 | Thyroid arm: keep TPO-antibody-positive participants |
| S8 | PFAS: add 2013–14 PFOA/PFOS (SSPFAS_H, weight `WTSSBH2Y`) |
| S9 | Unweighted models (to show how much the survey weights matter) |
| S10 | Morning-session participants only (testosterone) |

## 12. Entity-resolution evaluation (Q5)

- **Gold set:** 500 distinct normalised ingredient strings, sampled before the matcher is built,
  stratified by frequency: 150 head (top 1% by product count), 200 torso, 150 tail
  (frequency = 1). Seed 20260921.
- **Split:** 200 dev strings (used for tuning thresholds) and **300 held-out test strings, not
  looked at until the final evaluation**.
- **Labelling:** Claude drafts each label with an evidence link (CosIng / CTX / PubChem), and the
  project owner confirms or corrects it. Every row records annotator, status and date. Drafts that
  haven't been confirmed don't count as gold.
- **Labels:** `dtxsid`, or one of the classes `undisclosed_mixture` (e.g. parfum),
  `botanical_extract`, `polymer_or_UVCB`, `non_chemical`, `unresolvable`.
- **Metrics:** precision, recall and F1 per stage (exact, synonym, fuzzy, embedding) and
  cumulatively. Bootstrap 95% CIs (2,000 resamples). Abstention rate is reported separately.

## 13. What would count as a finding

- Every pre-registered estimate is reported, whatever its size or direction.
- Anything not listed here is labelled **post-hoc** in the report.

## 14. Deviations log

| Date | Section | Change | Reason |
|---|---|---|---|
| — | — | none yet | — |

## References

Barr DB et al. *Environ Health Perspect* 2005;113:192–200 (urinary creatinine as a covariate) ·
O'Brien KM et al. *Environ Health Perspect* 2016;124:220–7 (covariate-adjusted standardisation) ·
Carrico C et al. *J Agric Biol Environ Stat* 2015;20:100–20 (WQS) ·
Keil AP et al. *Environ Health Perspect* 2020;128:047004 (quantile g-computation) ·
Bobb JF et al. *Biostatistics* 2015;16:493–508 (BKMR) ·
Matta MK et al. *JAMA* 2019;321:2082–91 and 2020;323:256–67.
