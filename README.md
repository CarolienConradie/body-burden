# body-burden

**Question.** Which endocrine-active chemicals turn up in cosmetics, sunscreen, personal care and
household products? And does *measured* human exposure to them (NHANES biomonitoring) track with sex
hormones?

**Framing.** Hazard is not risk. This project shows in-vitro activity next to real-world exposure
dose, and it never labels a product "toxic". It is research and education, not medical advice.

**Status.** Phases 1–4 are built. Phase 4 (chemical identity, ToxCast endocrine evidence, product
profiles and a browser-based explorer) is waiting on two decisions: hosting, and the ToxCast
pieces a free API key would add. Human biomonitoring results come in Phase 5.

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
- [Phase 4 report](docs/phase4_report.md)
- [Target data model and lineage](docs/data_model.md)
- [Source config](config/sources.yaml)
