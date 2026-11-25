# Analysis plan: deviations log

The pre-registered plan ([analysis_plan.md](analysis_plan.md)) is frozen by its SHA-256
([analysis_plan.sha256](analysis_plan.sha256)); a pre-commit hook refuses edits to it.
Every change of plan is logged here instead, with date, section, what changed and why.

| # | Date | Plan section | Change | Reason | Before or after seeing outcomes? |
|---|---|---|---|---|---|
| 1 | 2026-09-21 | §14 | The deviations log lives in this file, not in §14 of the plan. | Editing the plan to log a deviation would change its hash. | Before (no outcome data loaded) |
| 2 | 2026-09-22 | §12 | Label classes renamed and split: `defined_chemical` replaces the bare "dtxsid" class. A DTXSID is recorded separately and may accompany *any* class (DSSTox also indexes many UVCBs and botanical extracts). The class list is otherwise as registered. | The registered wording mixed an identifier with a category; a surfactant like sodium laureth sulfate is both a UVCB and has a DTXSID. | Before (no gold labels, no matcher) |
| 3 | 2026-09-22 | §12 | Test labels are drafted **after** the matcher is frozen, not before it is built. Sequence: sample → split → dev labels drafted and confirmed → matcher built and tuned on dev only → matcher code and thresholds frozen (SHA-256 recorded) → test labels drafted and confirmed → one evaluation. | The drafter (Claude) also builds the matcher. Seeing test strings while labelling could leak into matcher rules. This keeps the registered intent ("not looked at until the final evaluation"). | Before |
| 4 | 2026-09-22 | §12, C1 | Parser 1.0.0 → 1.1.0 and gold set **resampled** (same seed and procedure). The 1.0.0 sample is archived in `gold/discarded/parser-1.0.0/`; its test file (SHA-256 `a289145aba521e55…`) was never opened. The 24 strings seen during 1.0.0 dev labelling that came up again were kept out of the new test split (10 swapped into dev). New population: 620 head, 8,906 torso, 51,685 tail strings. | Dev labelling exposed parser defects that fragment real ingredient names: commas inside locants ("1,2-hexanediol" → "2-hexanediol", a head string), may-contain brackets hiding their items, trailing sentences glued to the last ingredient, glued full stops, and OCR-garbled Colour Index numbers ("cl 15985"). Finding such defects is the dev set's job. Labelling fragments would have measured a parser bug, not the resolver. | Before (no labels written, no matcher, test unopened) |
| 5 | 2026-09-22 | C5 | The 200 **dev** labels were accepted in bulk by the owner (status `bulk_accepted`) instead of confirmed or corrected row by row. The review page recorded no individual decisions. | Owner's instruction. Consequence: the dev labels are effectively Claude's, so they no longer give an independent check on the matcher's builder. Dev is used only for tuning, so the cost is tuning against possibly-wrong labels (18 rows were flagged as uncertain), not a biased final score. The **test** labels still need genuine review, or the final evaluation must be reported as Claude-labelled, owner-accepted. | Before (matcher not tuned, test unopened) |
| 6 | 2026-09-22 | §12, C5 | The 300 **test** labels were accepted as drafted by Claude (status `bulk_accepted`), with no human review. | Owner's choice among full review, audit, or accept. Consequence: the final entity-resolution evaluation measures agreement between the matcher and its own builder's labels, not against an independent gold standard. It is reported as **Claude-labelled, unchecked by a person**, and its precision and recall are an upper-bound-leaning estimate. 14 test rows carried uncertainty flags. | Before (evaluation not yet run; matcher frozen) |
| 7 | 2026-09-22 | §4 | Thyroid antibody positivity uses **TPOAb ≥ 9.0 IU/mL** (not > 9). | The pre-registered check against the assay documentation: the CDC NHANES 2011–12 TPOAb laboratory procedure manual (Beckman Access 2), §13, gives the reference range as < 9.0 IU/mL. | Before (no thyroid or exposure data analysed) |

## Confirmations (not deviations)

| Date | Plan section | Check | Result | Evidence |
|---|---|---|---|---|
| 2026-09-21 | §8 | Do EPHPP, PHTHTE and PFAS share one subsample with identical weights? | Yes in 2013–14 and 2015–16. Files differ only by the ages each lab covered (urine from 6, or from 3 for 2015–16 phthalates; serum from 12). Weights are identical for every shared participant. Same for the 2011–12 subsample-A files. | [nhanes_structure.json](evidence/nhanes_structure.json) |
| 2026-09-21 | §5, S8 | Is the 2013–14 PFOA/PFOS surplus set inside PFAS_H? | Yes: all 1,954 SSPFAS_H participants are in PFAS_H. | [nhanes_structure.json](evidence/nhanes_structure.json) |
| 2026-09-22 | C1, deviation 4 | Did lint/typing clean-up of `parse.py` (after sampling) change parser 1.1.0's behaviour? | No. Re-parsing every product gives identical output: 332,120 mentions, content hash `b30ad447…0e07c35`. File SHA-256 is now `dd4c334f9cdc5ecf…`. From here the freeze is checked on this **output hash**, which is what defines the population, not on the file's bytes. | re-parse check in `scripts/check_parser_freeze.py` |

## Clarifications of the entity-resolution evaluation (§12), fixed 2026-09-22

Written after parsing but **before** the gold set was sampled, before any label was drafted
and before any matcher code existed.

**C1. Parser frozen** (superseded by deviation 4: parser 1.1.0, SHA-256
`f31a675aaac2c39ae4992855a7116214cd1d2dad419dfae42e3adc08b2fa147a`). Ingredient parsing and normalisation (`src/body_burden/resolution/parse.py`,
parser 1.0.0, SHA-256 `a5df65b934b982d9530a2b3bf4c77a3937582b808a5dea18e3c8cb4db6d96211`)
define the population of distinct strings. Frequency strata over that population:

| Stratum | Rule | Strings | Mentions |
|---|---|---|---|
| head | top 1% of strings by product count (≥ 61 products) | 571 | 218,191 |
| torso | 2–60 products | 8,539 | 57,460 |
| tail | exactly 1 product | 47,685 | 47,785 |

**C2. What a gold label records.**
- `label_class` ∈ {`defined_chemical`, `polymer_or_UVCB`, `botanical_extract`,
  `undisclosed_mixture`, `non_chemical`, `unresolvable`}.
  - `non_chemical`: text that isn't an ingredient (marketing, addresses, instructions, codes).
  - `unresolvable`: looks like an ingredient but can't be identified, or glues several
    ingredients into one string.
- `gold_inci`: the CosIng INCI name the string denotes, when one exists.
- `gold_dtxsid`: the DSSTox substance ID, taken from PubChem synonyms (an approved source; no
  CTX key needed), when one exists.
- A string is **resolvable** when it has a `gold_inci` or a `gold_dtxsid`.

**C3. When a prediction is correct.** The matcher returns at most one entity per string, or
abstains.
- A prediction is correct if it shares the gold DTXSID, or, when the gold has no DTXSID, the
  gold INCI entry.
- Any prediction for a non-resolvable string is a false positive. Abstaining on it is correct.
- Class accuracy (predicted class vs `label_class`) is reported separately.

**C4. Metrics.**
- *Stage precision*: correct ÷ predictions made at that stage (exact, synonym, fuzzy,
  embedding, each only on strings earlier stages left unresolved).
- *Cumulative recall*: correct predictions up to and including the stage ÷ resolvable strings.
- *Abstention rate* is reported too.
- Everything is reported per stratum, unweighted, and **mention-weighted**: strata weighted by
  their share of all mentions, since the head carries 67% of mentions but only 30% of the
  sample.
- 95% CIs: stratified bootstrap, 2,000 resamples, seed 20260921.

**C5. Labelling method.** Claude drafts each label from chemistry knowledge first, then
checks it against CosIng and PubChem. The project owner confirms or corrects every row, and
only confirmed rows count as gold.
- Limitation: the drafter and the matcher draw on the same reference dictionaries, so a
  dictionary error could make both wrong in the same way. Human confirmation is the safeguard.

**C6. Tuning rule** (fixed 2026-09-22, before any tuning run).
- Tune on the dev split only, by grid search over `fuzzy_min_score` {85, 88, 90, 92, 94, 96},
  `fuzzy_margin` {0, 1, 2, 4}, `embedding_min_cosine` {0.80, 0.85, 0.88, 0.90, 0.92, 0.95},
  `embedding_margin` {0, 0.02, 0.05}, and the PubChem route on or off.
- **Objective:** highest unweighted dev F1 (overall precision with overall recall).
- **Constraint:** every non-exact stage that makes at least 5 dev predictions must have dev
  precision ≥ 0.80. A stage that can't meet it is switched off.
- **Ties:** higher precision, then the simpler configuration (fewer stages on, stricter
  thresholds).
- The chosen config is re-run through the real matcher to confirm the grid reproduced it,
  then frozen.

## Clarifications for the NHANES analysis (§3–§11), fixed 2026-09-22

Written after the R toolchain was pinned and the drug lists were written, and **before** any
exposure distribution, detection rate or outcome model was computed.

**C7. Analytic sample.**
- "At least one hormone measured" means any of `LBXTST`, `LBXEST` or `LBXSHBG` is non-missing.
- **Drug exclusion.** An `RXQ_RX` record matches when any `;`-separated component of `RXDDRUG`
  equals, or starts with as a whole word, a `generic_name` in `seeds/sex_hormone_drugs.csv`
  (case-insensitive). The list was written and hashed before the match (SHA-256
  `3c3c6ec6…ebada93c`). The thyroid arm uses `seeds/thyroid_drugs.csv` (`311abc97…eb979428`).
- **Menopausal status** follows §3 exactly. Women with `RHQ031` refused, don't know or missing
  and aged under 55 are *unknown*.

**C8. Exposures.**
- **Σ DEHP** = Σ (concentration in ng/mL ÷ molar mass in g/mol) for MEHP, MEHHP, MEOHP and
  MECPP, giving µmol/L. Molar masses come from PubChem and are recorded with their CIDs. Σ
  DEHP counts as *detected* when any component is at or above its LOD.
- **2015–16 PFOA** = n-PFOA + Sb-PFOA and **PFOS** = n-PFOS + Sm-PFOS, as the NHANES
  documentation instructs; detected when either isomer is.
- **Detection rates** are computed in the analytic sample after exclusions 1–3 (urinary:
  pooled 2013–16; serum PFAS: 2015–16), then fixed in `docs/evidence/exposure_detection.json`
  before any outcome model runs.

**C9. Covariates and missing data.**
- **Education** (`DMDEDUC2` 1–5): refused, don't know and missing form their own category.
- **Poverty-income ratio:** missing values are set to the sample median, with a missing
  indicator.
- **BMI, cotinine, creatinine and exam session:** missing means complete-case for the model.
- **Strata:** men and women are analysed separately, so sex is not a covariate. Serum PFAS
  models use one cycle, so they have no cycle term and no creatinine.

**C10. Models.**
- **M1** is run for the primary outcomes and the two secondary outcomes (log free androgen
  index, log TT/E2).
  - Exposures detected in 30–70% of samples are estimated as detected vs not.
  - Benjamini–Hochberg q-values are computed within each (outcome, stratum), across all
    exposures in it.
- **M2** (gWQS): `q = 4`, `validation = 0.6`, `b = 100`, `rh = 100`, survey weight via
  `weights`, seed 20260921; positive and negative directions fitted separately.
- **M3** (qgcomp): `qgcomp.glm.noboot` with survey weights; the non-linearity check is
  `qgcomp.glm.boot` with `B = 500` and `degree = 2`.
- **M4** (BKMR): exposures are ln-transformed and standardised. The design adjustment the plan
  refers to is **ln(sampling weight) added as a covariate**, alongside the M1 covariates.
  Settings: `iter = 20000`, first 10,000 discarded, `varsel = TRUE`, seed 20260921.
- Any model that fails to fit or converge is reported as such, not dropped.

**C11. Sensitivity analyses.**
- **Scope:** S1–S6, S9 and S10 are run on M1; S8 on the M1 PFAS models; S7 on the thyroid arm.
- **S2 (multiple imputation below LOD):** each analyte-cycle LOD is fill × √2. A left-censored
  log-normal is fitted by maximum likelihood per analyte-cycle among subsample-B adults, and 20
  imputations are drawn from it below the LOD, combined with Rubin's rules (`mitools`).
- **S4 (covariate-adjusted standardisation):** ln creatinine is regressed on an age spline,
  race and a BMI spline within each stratum. The exposure is multiplied by predicted ÷ observed
  creatinine, and ln creatinine stays in the model (O'Brien et al. 2016).
- **S10 (morning session only):** applies to the testosterone and FAI models only.

**C12. Thyroid arm and sunscreen deep-dive.**
- **Thyroid arm (Q4, exploratory):**
  - Sample: adults ≥ 20 in 2011–12 subsample A with thyroid measures, after excluding
    pregnancy, thyroid-drug users and antibody-positive participants.
  - Men and women are pooled, with sex as a covariate.
  - Model: M1 only. §9's mixtures are defined for 2013–16.
  - Outcomes as in §4: TSH ln-transformed, the others untransformed.
  - Weight: `WTSA2YR`.
- **Sunscreen (Q3):**
  - Age groups 6–11, 12–19, 20–39, 40–59, ≥ 60.
  - Percentiles with `svyquantile(ci = TRUE, interval.type = "mean")`.
  - Creatinine-standardised BP-3 in µg/g = BP-3 (ng/mL) ÷ creatinine (mg/dL) × 100.

**C13. Urine-to-plasma conversion for BP-3 (§10): none qualifies.** Searched 2026-09-22, before
any NHANES BP-3 value was summarised.
- **Search:** PubMed, `(benzophenone-3[tiab] OR oxybenzone[tiab]) AND (plasma OR serum OR
  blood)[tiab] AND urin*[tiab] AND humans[mh]`, 54 results, plus the author search Janjua +
  benzophenone-3 + plasma.
- **Candidates:**
  - Janjua et al. 2004 (PMID 15191542): plasma maxima only; urine reported only as detectable.
  - Janjua et al. 2008 (PMID 18221342): median plasma and urine concentrations under maximal
    whole-body application, at different time points (plasma at hours, urine per 24 h), with
    no paired model.
  - Frederiksen et al. 2021 (PMID 32051500): matched serum and urine under real-world use, but
    its abstract reports only urine–seminal fluid correlations.
- **Also a mismatch in what's measured:** NHANES measures *total* urinary BP-3 (conjugates
  deconjugated), while the FDA threshold concerns *parent* BP-3 in plasma.
- **Consequence:** no conversion is applied. The report states that the NHANES distribution
  can't be placed against the 0.5 ng/mL plasma threshold.

**C14. Missing covariates: complete case, except the poverty-income ratio.** Written
2026-09-22, after the analytic table was built and before any outcome model was fitted. The
plan (§7) gives `INDFMPIR` a missing indicator but is silent on the rest. In the 3,179-person
hormone sample the other covariates are nearly complete: BMI missing for 34, urinary creatinine
for 47, serum cotinine for 1, education and exam session for none.
- **Rule:** `INDFMPIR` is imputed at the sample median with a missing indicator, as planned.
  Every other covariate is complete case within each model.
- **Reporting:** each model reports the number of observations it actually used, so any loss is
  visible rather than implied.

**C15. Detection tiers are now fixed.** `docs/evidence/exposure_detection.json`, written
2026-09-22 by `scripts/exposure_detection.py`, before any outcome model. Two notes on it:
- **Triclosan is a borderline call.** Detected in 70.55% of the sample, just inside the plan's
  ≥ 70% continuous tier. It is modelled as continuous because the rule says so, and the
  borderline is stated wherever triclosan is reported.
- **Detection is unweighted**, as §5 words it ("of the analytic sample"). The survey-weighted
  fraction is stored alongside each analyte for transparency, and does not move any analyte
  across a tier.

**C16. Estradiol below the LOD in postmenopausal women.** Counted 2026-09-22, before any model.
Estradiol is below the limit of detection for 174 of 748 postmenopausal women (23.3%), against
5 of 1,528 men (0.3%) and 7 of 628 premenopausal women (1.1%). The plan's rule stands: the
NHANES LOD/√2 fill is kept for the primary analysis and sensitivity S2 re-fits with multiple
imputation from a left-censored log-normal. Every estradiol result carries its stratum's
below-LOD share, because a quarter-censored outcome makes a ln-scale estimate fragile.

**Deviation 8. Degrees of freedom for M1 inference.** Decided 2026-09-22, at the first M1 run.

**What the plan said.** §7 fixes the covariates (age spline 3 df, race/ethnicity, poverty-income
ratio with a missing indicator, education, BMI spline 3 df, ln cotinine, exam session, exam
season, cycle, urinary creatinine) and §9 says the models are `survey::svyglm`. It said nothing
about degrees of freedom.

**What went wrong.** That covariate set costs 23–26 parameters. NHANES gives 30 design degrees of
freedom for the pooled 2013–16 subsample and 15 for 2015–16 alone. `survey` tests svyglm
coefficients against *residual* degrees of freedom (design df minus parameters), so:

| Arm | Design df | Parameters | Residual df |
|---|---|---|---|
| Urinary, pooled 2013–16 | 30 | 25–26 | 5–6 |
| Serum, 2015–16 only | 15 | 23–24 | **−7 to −8** |

A negative residual df produces no confidence interval at all (`qt` returns NaN), so the serum
arm could not be reported as pre-registered.

**What is done instead.** M1 tests and intervals use the **design degrees of freedom** (30 pooled,
15 for the serum arm), which is the convention in published NHANES analyses. p-values are
recomputed from the same t distribution as the intervals, so the two always agree. Every result
row carries `design_df`, `residual_df` and `n`, so the cost is visible.

**Why this is the weaker option, stated plainly.** Using design df is anti-conservative next to
Lumley's residual-df recommendation: intervals are narrower than the residual-df ones would be.
Sensitivity **S11** (added here) re-fits M1 with a reduced covariate set — age and BMI linear and
quadratic instead of splines, race/ethnicity collapsed to four groups, education to three — which
keeps residual df positive, and reports whether conclusions move.

**Disclosure.** This was decided *after* a first M1 run whose intervals were wrong (they used
design df while the p-values used residual df, so they disagreed). That run's estimates were
seen before this decision. The decision rests only on parameter counts against design df, not on
which estimates came out large or small; no estimate was used to choose a covariate set.

**C17. Education codes 7 and 9 are missing, not categories.** Found 2026-09-23 while debugging
M2. `DMDEDUC2` = 7 is "refused" and 9 is "don't know" (NHANES codebook), and they were entering
the models as two extra education levels holding 1 and 2 people. They are now set to missing, so
those 3 participants drop out of adjusted models under the complete-case rule (C14). M1 and M3
were re-run after the fix. The tiny cells were also what made the WQS bootstrap fail: a resample
that missed them left a rank-deficient design.

**Deviation 9. WQS repeated holdouts: 100 → 20.** Decided 2026-09-23, on measured runtime.

**What the plan said.** §9: gWQS with quartiles, 40/60 train/validation, 100 bootstraps, 100
repeated holdouts, both directions.

**Why it changed.** Measured on this machine (12 cores, 8 workers): one urinary fit at b = 100,
rh = 100 takes **about 2 hours**, and one serum fit about 0.4 hours. M2 needs 3 outcomes × 3
strata × 2 directions × 2 mixtures = 36 fits, so the pre-registered specification is roughly
**43 hours** of compute. That is not a statistical objection to the specification, only a budget
one, and it is stated as such.

**What is done instead.** Bootstraps stay at 100, which is what stabilises the chemical weights.
Repeated holdouts drop to **20**, which is what averages over the train/validation split. The
standard deviation of the WQS index across those 20 holdouts is reported with every estimate, so
a reader can see how much the split still moves the answer. Cost: about 9 hours.

**Risk this carries.** Fewer holdouts means a noisier index estimate and a slightly optimistic
interval. Where M2 and M3 disagree, qgcomp (M3, no holdout splitting) is the one to trust on
magnitude.

**Deviation 10. BKMR: Gaussian predictive process and 10,000 iterations.** Decided 2026-09-23, on
measured runtime.

**What the plan said.** §9, M4: `bkmr` with component-wise variable selection, 20,000 iterations,
10,000 burn-in, seed 20260921.

**Why it changed.** BKMR inverts an n × n kernel matrix at every iteration. Measured here with
n = 1,507 and 16 exposures: **100 iterations take 378 seconds**, so 20,000 iterations is about
**21 hours per model**, and M4 has 18 models (3 outcomes × 3 strata × 2 mixtures) — roughly 378
hours.

**What is done instead.**
1. **Gaussian predictive process with 50 knots**, the approximation `bkmr`'s authors provide for
   exactly this case. Knot locations are the centres of a 50-cluster k-means on the standardised
   exposure matrix (seed 20260921), rather than a space-filling design, so no extra dependency is
   added. Measured cost: 27 seconds per 100 iterations, a 14-fold saving.
2. **10,000 iterations with 5,000 burn-in** instead of 20,000/10,000.

Together these bring M4 to roughly 8 hours of compute, run 4 models at a time.

**Risk this carries.** The predictive process approximates the kernel, so posterior inclusion
probabilities are less sharp than a full-rank fit would give, and a shorter chain samples the
posterior less thoroughly. Both push M4's conclusions toward "no strong evidence", which is the
direction that suits a null result, so M4's nulls are the weakest of the three mixture methods
and are reported as such. A convergence diagnostic (first-half versus second-half posterior means
of the exposure-response summaries) is written next to every estimate so the reader can see
whether the chain settled.

**Deviation 9, amendment. WQS repeated holdouts: 20 → 10.** Decided 2026-09-23, before any WQS
fit was kept.

The first fit under the rh = 20 setting took 2 hours 14 minutes while BKMR held four cores, which
puts the 36 fits at roughly three days of a personal laptop. Halving the holdouts halves that.
Bootstraps stay at 100.

Two things make this less bad than it sounds, and one makes it worse:

- The run now **checkpoints every finished fit** (`data/results/m2_wqs_partial.csv`) and skips
  completed fits on restart, so a partial M2 is reportable as a partial rather than lost.
- The **standard deviation of the index across holdouts is reported with every estimate**, so the
  extra noise this buys is visible in the output rather than hidden in it.
- Against that: 10 holdouts is a thin average over the train/validation split, and M2's interval
  is now the least trustworthy of the three mixture methods. Where M2 and M3 disagree, qgcomp is
  the one to believe, and the report says so.

No WQS fit had been written when this was decided, so nothing was selected on the basis of a
result.

**C18. A defect in the WQS reporting code, found and fixed before publication.** 2026-09-24.

The first WQS run wrote a **negative p-value** (−0.0499) into
`data/results/m2_wqs_partial.csv`, which is impossible and was the tell.

**Cause.** For a repeated-holdout fit, `gWQS`'s `summary()$coefficients` has the columns
`Estimate | Std. Error | 2.5 % | 97.5 %` and **no p-value at all**. The reporting code took column
4 as the p-value, so every "p" in that run was really the upper bound of the index's
across-holdout interval.

**Fix.** The estimate, standard error and interval are now read from those columns by name. The
p-value is derived from the across-holdout distribution as `2 * pnorm(-|beta| / SE)` and stored in
a column named `p_value_holdout`, so nobody can mistake it for a design-based test. Both the
across-holdout SD and the holdout count travel with every estimate.

**What was discarded.** All 7 completed fits from that run were thrown away and M2 restarted from
scratch, rather than keeping the estimates and patching the p-values: the checkpoint file exists to
make that cheap. The discarded file is kept at
`data/results/logs/m2_wqs_partial.DISCARDED.csv` so the mistake stays visible.

**Why it matters beyond this bug.** Nothing in the pipeline would have caught it: the unit checks
in `r/test_helpers.R` cover the design-based helpers, not the mixture wrappers, and an impossible
p-value in a results table is exactly the kind of thing a reader is entitled to assume has been
checked. `tests/test_results_sanity.py` now checks every result file that exists: probabilities
inside [0, 1], intervals that bracket their own estimate, q-values never below their p-values,
positive sample sizes, and finite effect sizes. It was verified against the discarded file - it
fails on it, and passes on the current results.

**C19. How WQS enters the mixture-method comparison (§9), and its multiplicity family.**
2026-11-20. Decided after every result was known. It changes how results are presented, not any
estimate, interval or q-value.

**What the plan said.** §9: "M2–M4 are compared on direction, magnitude and top-weighted
chemicals." The comparison first published (`docs/method_comparison.md`, 2026-09-24) showed
qgcomp and BKMR only. The WQS figures were computed into `method_comparison.json` but never
rendered, while the README described the comparison as covering all three methods. An audit on
2026-11-20 found the gap.

**What is decided.**

- WQS now appears in the comparison with both of its fits per cell: magnitude (% per quartile
  step), the top-weighted chemical of each index, and whether the two fits share a sign.
- **WQS does not vote in the qgcomp–BKMR direction count.** Each WQS index has its weights chosen
  to point one way, and the reported estimate is refitted on held-out rows without that
  constraint, so a single fit's sign is not a direction. Two fits that share a sign are, and that
  is counted separately: 14 of 18 cells, and where they do, the sign matches qgcomp in 11 of 14
  (`docs/evidence/method_comparison.json`). The code previously said WQS "cannot vote" because it
  is "constrained to a direction by construction". That was inaccurate — 18 of 36 fits come back
  against their constraint — and the comment now gives the reason above.
- **Multiplicity.** The plan's multiplicity rule is written for M1. M2's q-values were computed
  within each (outcome, stratum, direction) family, and every such family holds exactly two tests
  (urinary and serum), so a WQS q-value is at most twice its p-value. This is the choice in the
  analysis that most flatters a result, which is why it is recorded here. `phase5_report.md`
  already says so, and the four WQS fits with q < 0.05 are to be read as nominal.

**Exploratory addendum 1. The contraception comparison.** Added 2026-09-28, **outside the
pre-registered plan and deliberately not part of its results.**

The plan excludes anyone taking a sex-hormone medication from every model (exclusion 3). This
addendum looks at exactly those people, in `r/contraception.R`, and it exists for one reason: a
reader has no way to judge "no association with environmental chemicals" without knowing what a
real hormonal difference looks like.

**What it is.** Survey-weighted geometric means of testosterone, estradiol and SHBG in women aged
20–49 with a subsample-B weight, not pregnant and not breastfeeding, comparing those taking an
oestrogen or progestogen (n = 84–85 depending on the hormone) with those not (n = 744–801). The
contrast comes from a `svyglm` on the same design rather than from `svycontrast` on `svyby`
output, because the latter only exposes the diagonal of the covariance matrix and would treat the
two groups as independent samples when they are subsets of one design.

**What it found.** Estradiol 79.3% lower (95% CI −85.5% to −70.3%), SHBG 134.0% higher (106.6% to
165.0%), total testosterone essentially unchanged (−1.5%, interval spanning zero). That is the
textbook pharmacology of a combined contraceptive, and it is 6 to 10 times the size of the largest
association anywhere in the 180 pre-registered estimates (PFNA against estradiol, −13.1% per
doubling, q = 0.22).

**What it is not.** Descriptive, not causal. Nobody is randomised to contraception, and the groups
differ in every way that leads someone to take one. NHANES records the medication but never the
indication, so some of these women are taking hormones for endometriosis, acne, heavy bleeding or
menopause. Menopausal status is deliberately not used to define the group, because it is derived
partly from periods, which a contraceptive changes.

**Why it is recorded here rather than in the results.** It was specified after the outcome data
had been examined, which is exactly what the pre-registration exists to prevent, so it must not be
read as a pre-registered finding. Its purpose is calibration for a lay reader, and the explorer
presents it that way.

## Addendum: what this study could have detected (post-hoc, 2026-11-23)

**This is a post-hoc analysis, labelled as plan §13 requires. It is not part of the
pre-registered results, and it changes none of them.**

The plan says a null is reported as a finding with the same prominence as a non-null one (§2,
§13). It does not say how a reader should size that null, and without a number the honest answer
to "so there is no effect?" is "we could not tell you either way". This addendum supplies the
number.

**What it is.** For every primary estimate, the smallest effect that model would have rejected
80% of the time — computed in `r/mde.R` from the standard error and design degrees of freedom the
models already wrote, at two thresholds: the nominal α = 0.05 a single test faces, and the
Benjamini–Hochberg rung α = q/k an estimate has to clear when it is the only signal in its family
of k. It fits nothing and reads no estimate, so it cannot disagree with the results it annotates.

**What it is deliberately not.** Post-hoc ("observed") power, which is a function of the observed
effect and adds nothing to the p-value already reported. The minimum detectable effect is a
property of the design, computed before looking at β.

**What it found.** Across the 180 pre-registered primary estimates, the median detectable effect
is **6.9% per doubling** at the corrected threshold (4.6% nominal). It is not evenly spread:

| Arm | Median detectable effect | What its null means |
|---|---|---|
| Urinary, men (n ≈ 1,500) | **3.2%** | An effect much above 3% would probably have shown up |
| Urinary, post- and premenopausal women | 6.8–7.9% | Moderate effects would probably have shown up |
| Serum PFAS, men | 7.5% | Moderate effects would probably have shown up |
| Serum PFAS, women (n ≈ 300–360) | **18.3–18.9%** | Leaves almost everything possible |

Each figure is the median across that cell. "Would probably have shown up" is 80% power exactly:
one effect in five of that size would still have been missed.

**None of the 180 estimates was large enough that its own model would have found it 80% of the
time.** The largest, PFNA against estradiol in premenopausal women (−13.1%, q = 0.22) — described
in the Phase 5 report as the most interesting thing in the analysis — sits below even the bare
significance threshold for that cell (20.1%), and that model had **17% power** to detect an effect
of the size it reported.

**What it costs to say.** The thresholds inherit deviation 8: they use the design degrees of
freedom, like every p-value and interval in this project, which is anti-conservative. The true
detectable effects are therefore a little **larger** than the ones reported here, which flatters
the study. Said plainly rather than buried: this addendum is, if anything, generous to the null.

**Why it is recorded here rather than in the plan.** It was specified after the outcome data had
been examined. It makes no new claim about any chemical; it bounds the claims already made.

## Addendum: controls and calibration (post-hoc, 2026-11-24)

**Post-hoc, labelled as plan §13 requires. It changes no pre-registered result.**

The plan reports a null as a finding (§2, §13) and corrects with Benjamini–Hochberg within each
(outcome, stratum) family (§9). It does not ask whether the estimation path can find a real
association, nor whether the p-values it corrects are calibrated. Both are now measured.

**Positive control** (`r/controls.R`). Serum cotinine is promoted from covariate to exposure and
run through the identical path M1 uses. One criterion, stated before the model ran: cotinine
against total testosterone in men must come back positive and significant, the direction
replicated in these cycles (*Scientific Reports* 2024, NHANES 2011–16, n = 7,797). It does:
**+0.91% per doubling (+0.35 to +1.47), p = 0.0023**. Smoking against SHBG and estradiol is
reported with **no** criterion, because that literature is inconsistent and asserting a direction
would be inventing a known answer. A sham exposure comes back null.

**Calibration** (`r/permute.R`, 200 permutations). Two schemes were run, and the simpler one is
wrong: shuffling exposures between people breaks the exposure–covariate link as well as the one
under test, which makes a shuffled exposure a cleaner predictor than a real one and inflates the
nominal hit rate to 10.6%; it also disturbs the design, with the serum arm's degrees of freedom
wandering between 7 and 15 instead of holding at 15. Freedman–Lane shuffles only the residual
part of the outcome and leaves the exposure alone. Under it:

- The nominal hit rate is **6.2%** overall against 5% expected, and **5.2%** in the best-powered
  cell (urinary, men). The inference is mildly anti-conservative — this is what deviation 8 costs,
  measured, and it is small.
- The grid produces a median of **11** nominally significant estimates under the null, 90% of runs
  between 5 and 17. The observed 10 is ordinary. The report's "9 expected by chance" was very
  nearly right.
- **7.4% of (outcome, stratum) families throw up a survivor under the complete null**, and with
  nine such families that is a survivor somewhere in the grid in **52% of runs**. The
  pre-registered correction is weaker than "corrected for multiple testing" sounds, in the same
  way C19 already records for WQS. The analysis found zero survivors, which under this design is
  a stronger result than it appears.

**What it does not do.** It does not revisit any estimate. The negative control here is a sham
exposure and a permutation null, both of which destroy confounding; a negative-control *outcome*,
which would preserve confounding and so test for it, needs a variable the analytic table does not
carry and was not attempted.

---

## Deviation 10, amendment. The pre-registered iterations restored (2026-11-24)

**This partly undoes deviation 10, in the direction of the plan.** Four chains of **20,000
iterations with 10,000 burn-in** — §9 as written — with deviation 10's 50-knot Gaussian predictive
process retained.

**Why the original cut does not hold.** Deviation 10 halved the iterations on a measurement of
**378 seconds per 100 iterations**, giving 21 hours per model. That measurement was taken on the
**full-rank** model. The same deviation then replaced the full-rank kernel with the 50-knot
predictive process, noting a 14-fold saving in passing, and the iteration count was never
revisited. Re-measured on the model as it is actually fitted
([`docs/evidence/bkmr_convergence.json`](evidence/bkmr_convergence.json)):

| Model | n | Exposures | Per iteration | 20,000 iterations |
|---|---:|---:|---:|---:|
| urinary / ln_TT / men (the largest) | 1,507 | 16 | 0.054 s | **0.30 h** |
| serum / ln_E2 / premenopausal (the smallest) | 304 | 4 | 0.003 s | **0.017 h** |

So the pre-registered length costs roughly 0.3 hours for the worst model rather than 21, and the
cut was unnecessary from the moment the predictive process was adopted.

**What else changed, and this part is not a restoration.** The plan specified a seed, not a number
of chains, and deviation 10 ran one. One chain cannot distinguish "the sampler explored the
posterior" from "the sampler stayed where it started", and the diagnostic deviation 10 introduced
— the gap between the first and second half of that chain, in units of the estimate's own
posterior SD — inherits the problem, has no effective-sample-size component, and is computed on
the single reported contrast rather than on the parameters that produce it. It is replaced by
**split R̂ and effective sample size across four chains, on every monitored parameter**, with a
stated threshold: R̂ < 1.05 and ESS ≥ 400. Both diagnostics are kept in the results file so the
two can be read against each other.

**What this changed in the results, stated plainly.** 5 of the 18 models meet the threshold and
13 do not, and **both of the intervals M4 previously reported are withdrawn**:

- serum PFAS → estradiol, premenopausal: R̂ 1.164, and its worst parameter down to **53
  effective draws of the 40,000 retained**. It is the only interval in the grid that excludes
  zero.
- urinary → estradiol, postmenopausal: R̂ 1.104, and at the pre-registered iteration count its
  interval crosses zero on its own.

Every interval M4 can still report contains zero. The full table, the comparison against the
superseded diagnostic, and a monitored parameter that turned out to monitor nothing are in the
[convergence appendix](convergence.md).

**Direction of the change.** Unlike deviation 10, this one does not flatter the null. It removes
two of the three results this project had that pointed in a direction, and replaces them with
"the model could not be made to answer". That is a worse-looking analysis and a more honest one.
