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
