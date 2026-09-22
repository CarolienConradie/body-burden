# body-burden

**Question.** Which endocrine-active chemicals turn up in cosmetics, sunscreen, personal care and
household products? And does *measured* human exposure to them (NHANES biomonitoring) track with sex
hormones?

**Framing.** Hazard is not risk. This project shows in-vitro activity next to real-world exposure
dose, and it never labels a product "toxic". It is research and education, not medical advice.

**Status.** Phase 3 (entity resolution) is complete. On the held-out test split it reaches
precision 0.905 and recall 0.896 per string, and 0.965 and 0.961 per product mention. The
test labels are Claude-drafted and weren't checked by a person, so these figures lean
optimistic. No chemical-hormone results exist yet, by design: they come after the
registered plan is applied in Phase 5.

```bash
make setup   # pinned Python 3.12 environment + pre-commit hooks
make all     # download public raw data -> contracts -> dbt build + tests -> evidence
make check   # ruff, mypy --strict, pytest
```

- [Phase 1 source verification](docs/phase1_source_verification.md): evidence in
  [`docs/evidence/source_verification.json`](docs/evidence/source_verification.json)
- [Pre-registered analysis plan](docs/analysis_plan.md) (hash-locked) and its
  [deviations log](docs/analysis_plan_deviations.md)
- [Phase 2 report](docs/phase2_report.md)
- [Phase 3 report](docs/phase3_report.md)
- [Target data model and lineage](docs/data_model.md)
- [Source config](config/sources.yaml)
