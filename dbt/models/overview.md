{% docs __overview__ %}

# body-burden warehouse

Which endocrine-active chemicals turn up in cosmetics, sunscreen, personal care and household
products, and does measured human exposure to them track with sex hormones?

> **Hazard is not risk.** An assay hit means a chemical *can* act on a hormone target at some
> concentration in a dish. It says nothing about how much reaches a person from a product. There
> is no product score anywhere in this warehouse, and nothing is labelled "toxic". Research and
> education only, not medical advice.

## How to read this project

**`staging`** — one view per published file, variable names kept exactly as the source publishes
them so anything here can be traced back to a codebook. NHANES models stack all loaded cycles and
are keyed on `(cycle, SEQN)`.

**`intermediate`** — the joins that need explaining: CosIng to DTXSID by CAS number, ToxCast
endpoints sorted into endocrine families, and per-chemical activity with its cytotoxicity context.

**`marts`** — what the explorer and the reports read: product and chemical dimensions, the
product × ingredient fact with match confidence, and the endocrine evidence per chemical.

## Two things worth knowing before using any of it

**Evidence comes in four escalating standards, and they disagree.** For each chemical and
endpoint family the evidence mart reports endpoints *tested*, *active*, *active below the
chemical's cytotoxicity burst* (specific), and *active, specific and replicated across samples*.
Most activity disappears between the second column and the fourth. A flag built on "any active"
would be counting noise and dying cells.

**Match confidence is not decoration.** Ingredient strings are resolved by a five-stage matcher
whose fuzzy and embedding stages were right 74% and 40% of the time on a held-out, sealed test
set. Every match from those stages carries `match_confidence = 'low'`. A chemical that cannot be
matched is reported as *not tested*, never as inactive.

## Conventions

- Sources read parquet in place through `external_location`; raw data is never copied into the
  database and never committed to the repository.
- Tests are not only schema tests: `known_answer_endocrine_evidence` asserts that estradiol and
  bisphenol A come out as replicated ER agonists and that sucrose does not, so a pipeline that
  breaks this way fails loudly.
- The human analysis that consumes this warehouse is pre-registered and hash-locked; see
  `docs/analysis_plan.md` and its deviations log in the repository.

{% enddocs %}
