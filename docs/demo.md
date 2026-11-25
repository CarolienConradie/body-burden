# A 60-second demo

For showing the project to someone who has not seen it. Everything here runs from a clone with
the data already built; nothing needs a network.

## The script

**0:00 — The question, and the trap.** "Which hormone-active chemicals are in everyday products,
and do the levels in people track with their hormones?" Open the explorer (`make explorer`,
<http://localhost:8765>). The front page opens on findings, not a search box.

> "The easy version of this project is a scary-sounding list. The hard part is that a lab hit
> means a chemical *can* act on a hormone target in a dish — it says nothing about how much
> reaches a person. Those two things are kept apart here. There is no toxicity score, because no
> honest single number exists."

**0:15 — Evidence shrinks under scrutiny.** Scroll to *What a stricter standard does to the
evidence*. 758 chemicals tested for oestrogen-receptor agonism, 234 active, 164 below the
concentration that kills the cells, **16** replicated.

> "A 'contains an endocrine disruptor' label would count the first column."

**0:25 — The null, and how big it is.** Open *What happened when these chemicals were measured in
people*.

> "180 pre-registered estimates in 3,179 adults. None survived correction. That is the finding —
> it was pre-registered as a possible answer, and the plan is hash-locked so it could not be
> rewritten afterwards."

Then the line that matters:

> "But 'we found nothing' is only a result if the study could have found something. In men's
> urinary models the typical model could have detected a 3.2% difference per doubling and did
> not, so an effect much larger than that would probably have shown up. In the serum PFAS arm in
> women the figure is 19% — that null leaves almost everything possible. Most projects stop at
> 'no significant association'. This one says which of its nulls are worth anything."

**0:40 — Why believe the machine.** Show `docs/evidence/phase5.json` → `controls`, or say it:

> "Two checks. Send cotinine through the identical estimation path and it finds smoking against
> testosterone at p = 0.002, so the path can find a real effect. Then refit all 180 estimates 200
> times with the exposure–outcome link broken: chance alone produces a surviving association
> about half the time in this design, because the correction runs within nine separate families.
> This analysis produced none."

**0:50 — Reproducibility as a test, not a claim.**

```bash
make verify
```

> "Re-derives every published number and fails if one moved. M1 comes back byte for byte in ten
> seconds. CI does the same from raw data on Linux, comparing numerically because hashes cannot
> survive a platform change."

**0:58 — Close.**

> "The headline is a null, reported at its real strength, with the next study's sample size
> written down."

## If they ask what you got wrong

This is the best answer in the project. Do not bury it.

> "The mixture model ran one chain and judged convergence by comparing its two halves. That
> cannot tell you a sampler reached the right place, only that it stayed where it went. Four
> chains at the pre-registered length, gated on split R-hat and effective sample size, leaves 5
> of 18 models reportable — and it withdrew both intervals I had published. The only interval in
> the whole grid that excluded zero had a parameter down to 53 effective draws of the 40,000
> retained. Underneath that, the pre-registered iteration count had been halved on a cost
> measurement taken before the model was changed; re-measured, the model was 70 times cheaper
> and the cut had been unnecessary for two months. And while writing it up I found that one of
> the parameters I thought I was monitoring was frozen — the package only reconstructs it on
> request — which the results file had been reporting as a constant the whole time and nobody
> read the column."

Then: `docs/convergence.md` has the table, and the deviation log carries the amendment with the
direction of the change stated — this one made the analysis look worse, not better.

## If they have five minutes instead of one

| Show | Why it lands |
|---|---|
| `docs/analysis_plan_deviations.md` | 10 deviations and 19 clarifications, each dated with its cost — including two models that turned out computationally impossible, and the measurement that proved it |
| `make r-models` | Every model script against a synthetic fixture in two to three minutes; the positive control fails there on purpose |
| `docs/figures/detectable-effects.png` | One picture: every estimate below what its own model could detect |
| A chemical page in the explorer | Octinoxate — active in the thyroid family *only at cytotoxic concentrations*, with the EU annex status beside it |
| `docs/convergence.md` | 13 of 18 mixture models failed their diagnostics, so two published intervals were withdrawn — and the only interval in the grid that excluded zero had a parameter down to 53 effective draws |
| `docs/next_study.md` | What it would take to answer the question properly, in sample sizes |

## Commands, in order

```bash
make explorer
```

```bash
make verify
```

```bash
make r-models
```
