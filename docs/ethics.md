# Ethics, limitations and how this could be misused

This project takes a subject people are frightened about — chemicals in the things they put on
their skin — and builds a searchable interface over it. That combination can do harm even when
every number is correct. This document says how, and what the project does about it.

**It is research and education, not medical advice.** Nothing here establishes that any product,
ingredient or chemical has harmed anyone.

## The one sentence that matters

**Hazard is not risk.** A ToxCast hit says a chemical *can* act on a hormone target at some
concentration in cells or proteins in a dish. It says nothing about how much of that chemical
reaches a person from a product, which is the part that would make it a risk. This project
deliberately does not compute a product "toxicity score", because any single number would be read
as a risk estimate that the underlying data cannot support.

## How this could be misused, and what stops it

| Misuse | What makes it possible | What is done about it |
|---|---|---|
| Screenshotting the explorer as a "toxic products" list | Product pages name real brands next to endocrine evidence | No score, no ranking, no "safe/unsafe" label. Every evidence strip states that the chemical was tested in cells, not in people. Products are searched, not leaderboarded |
| Reading "active in ToxCast" as "harmful" | 234 of 758 chemicals in these products have some ER-agonist activity | The mart reports four escalating standards side by side (tested, active, active below cytotoxicity, replicated). Most "any active" hits do not survive the stricter ones — the shrinkage is shown, not hidden |
| Treating an ingredient list as a dose | Ingredient lists have no concentrations | Stated wherever product profiles appear. No exposure is derived from a label |
| Quoting the null result as "chemicals are proven safe" | 0 of 180 estimates survive correction | The report says what a null does and does not license: these are cross-sectional associations with one spot urine sample per person, which is a weak measure of long-run exposure. Absence of evidence in 3,179 adults is not evidence of absence |
| Quoting the one surviving association as a scare headline | Propylparaben vs total T3 survives at q = 0.029 | Reported with its effect size (about 1% per doubling), its multiplicity (1 of 240), and its single cycle. Small and fragile is said in the same breath as significant |
| Using the FDA 0.5 ng/mL threshold as a pass/fail line for individuals | The number is widely quoted out of context | The comparison is refused outright. That figure is a *plasma* concentration under maximal-use dosing; NHANES measures *total* BP-3 in spot urine under ordinary use. The literature search for a conversion is logged (C13) and none qualifies. The threshold is also a trigger for further toxicology testing, not a safety limit |

## What the data cannot do

- **No causation.** Exposure and hormones are measured at the same visit. A hormone difference
  could as easily change behaviour (and so exposure) as the reverse.
- **One urine sample.** Most of these chemicals clear in hours. A single spot sample is a noisy
  proxy for habitual exposure, which biases associations toward the null — one reason a null
  result here is weaker evidence of "no effect" than its confidence intervals suggest.
- **No product-to-person link.** Nobody in NHANES is linked to the products in the warehouse. The
  two halves of this project meet at the chemical, never at the person.
- **Ingredient lists are incomplete.** "Parfum" can hide dozens of substances legally. Botanical
  extracts are mixtures. The matcher labels these as classes rather than guessing.
- **Coverage is partial.** 131,649 of 332,120 ingredient mentions (40%) link to a chemical ToxCast
  has tested. A chemical with no match is shown as *not tested* — never as inactive.
- **ToxCast is incomplete too.** Without a CTX API key this project has no curve-fit caution
  flags, no ER/AR pathway-model scores, no CERAPP/CoMPARA predictions and no administered-
  equivalent doses. The last of those is exactly what would put lab potency next to a real-world
  dose, and its absence is why no dose comparison appears anywhere.

## Whose data this is

- **NHANES** participants consented to research use of de-identified data. No record here
  identifies anyone; the smallest cell reported is 30 participants, and quantiles are suppressed
  below that.
- **Open Beauty Facts / Open Products Facts** are contributor-built and openly licensed (ODbL 1.0
  for the database, DbCL 1.0 for its contents). The products carry real brand names, and
  contributor data can be wrong, stale, or regional. A product page reflects what a contributor
  typed off a label at some point, not a manufacturer's statement.
- **CosIng** is the European Commission's database, reused under CC BY 4.0, which requires
  attribution. **ToxCast** is CC0; **PubChem** and **NHANES** are US Government works (some
  synonyms deposited in PubChem carry their depositors' terms).
- **California Safe Cosmetics Program** data states no licence. It is a California public record,
  used here with attribution, and only as counts of reports per chemical.
- Nothing in this project needs a paid licence or a private API key.

## On naming brands

The explorer shows real products because a chemical-level view with the products removed would be
useless for the stated question and would also be less honest — it would hide which evidence is
about which everyday item. The mitigation is the framing, not anonymisation: no scores, no
rankings, no safety verdicts, and the hazard-is-not-risk caveat on every page that shows evidence.

If a manufacturer believes a product's ingredient list here is wrong, the fix belongs upstream in
Open Beauty Facts, and the snapshot date of every product is recorded so a correction can be
traced.

## Where the honesty is enforced mechanically, not by intention

- The analysis plan is **hash-locked** (`docs/analysis_plan.sha256`, checked by a pre-commit hook
  and by CI). Every later decision is dated in `analysis_plan_deviations.md` — 10 deviations and
  18 clarifications so far, including the ones that make the project look worse.
- Exposure **detection tiers were computed and committed before any outcome model ran**, so no
  chemical could be promoted to "continuous" after seeing what it did to a hormone.
- The entity-resolution test split was **sealed** until the matcher was frozen by file hash, and
  the evaluation ran once.
- Every number in the reports is generated into `docs/evidence/*.json` by a script. Prose quotes
  those files; it does not restate them from memory.
- A **known-answer test** in the warehouse asserts that estradiol and bisphenol A come out as
  replicated ER agonists and sucrose does not. A pipeline that breaks this way fails loudly.

## What I would tell a reader in one paragraph

Some chemicals used in everyday products can act on hormone targets in laboratory assays, and that
activity shrinks a lot once you demand that it happen below the concentration that kills the
cells and that it replicate. People carry measurable amounts of many of these chemicals. In this
analysis, across 180 pre-registered tests in 3,179 US adults, those amounts did **not** track with
sex hormones in any way that survives honest accounting for multiple testing. That is neither
reassurance nor alarm: it is one cross-sectional look, with a weak exposure measure, at a question
that deserves better data than any of us currently have.
