# body-burden: one command rebuilds everything from public raw data.
#   make setup   create the pinned environment
#   make all     download raw data, validate contracts, build + test the warehouse, write evidence
SHELL := /bin/bash
PY := .venv/bin/python
export DAGSTER_HOME := $(CURDIR)/.dagster
export BODY_BURDEN_DATA := $(CURDIR)/data
DAGSTER := .venv/bin/dagster asset materialize -m body_burden.defs
TODAY := $(shell date -u +%F)
PERMUTATIONS ?= 200
TOLERANCE ?= 1e-6
SCHEME ?= freedman-lane

# Dagster refuses to start unless its home folder exists; it is git-ignored, so create it.
$(DAGSTER_HOME):
	mkdir -p $@

.PHONY: setup embedding lock dbt-manifest lint typecheck test check ingest ingest-nhanes ingest-static ingest-snapshots dbt evidence all docs clean \
	resolution marts explorer-data explorer-site parser-check gold-verify resolve-dev freeze-matcher resolve-test \
	analysis-models receipt verify bkmr-benchmark \
	r-test validate mde controls r-models permute

setup:
	python3.12 -m venv .venv
	.venv/bin/pip install -q --upgrade pip uv
	.venv/bin/uv pip sync requirements.lock --python $(PY)
	.venv/bin/uv pip install -e . --no-deps --python $(PY)
	.venv/bin/pre-commit install
	mkdir -p $(DAGSTER_HOME)

embedding:          ## optional: the matcher's embedding stage (PyTorch, CPU build on Linux)
	if [ "$$(uname)" = "Linux" ]; then \
	  .venv/bin/uv pip install --python $(PY) torch==2.14.0 --index-url https://download.pytorch.org/whl/cpu; fi
	.venv/bin/uv pip install --python $(PY) "sentence-transformers==6.1.0" "torch==2.14.0"

lock:
	.venv/bin/uv pip compile pyproject.toml --extra dev --universal --python-version 3.12 -o requirements.lock

lint:
	.venv/bin/ruff check src tests scripts
	.venv/bin/ruff format --check src tests scripts

typecheck:
	.venv/bin/mypy

# The Dagster definitions load dbt's manifest, so every Dagster command and the tests need it.
MANIFEST := dbt/target/manifest.json
$(MANIFEST): $(wildcard dbt/models/*/*.sql dbt/models/*/*/*.sql dbt/models/*/*.yml dbt/models/*/*/*.yml dbt/seeds/*) dbt/dbt_project.yml
	cd dbt && ../.venv/bin/dbt parse --profiles-dir . --quiet

dbt-manifest: $(MANIFEST)

test: $(MANIFEST)
	.venv/bin/pytest

check: lint typecheck test

ingest-nhanes: $(MANIFEST) | $(DAGSTER_HOME)
	for c in G H I; do $(DAGSTER) --select 'key:"raw/nhanes/*"' --partition $$c; done

ingest-static: $(MANIFEST) | $(DAGSTER_HOME)
	$(DAGSTER) --select 'key:"raw/cscp_reports" or key:"raw/toxcast/*"'

ingest-snapshots: $(MANIFEST) | $(DAGSTER_HOME)
	$(DAGSTER) --select 'key:"raw/open_beauty_facts" or key:"raw/open_products_facts" or key:"raw/cosing/*"' --partition $(TODAY)

ingest: ingest-nhanes ingest-static ingest-snapshots

dbt: $(MANIFEST) | $(DAGSTER_HOME)
	# Everything except models that read files built later by Python assets (resolution, marts).
	$(DAGSTER) --select '(key:"seeds/*" or key:"staging/*" or key:"intermediate/*") and not (key:"derived/*"+ or key:"marts/*")'

evidence:
	$(PY) scripts/check_nhanes_structure.py > /dev/null
	$(PY) scripts/phase2_quality_report.py > /dev/null
	$(PY) scripts/phase4_report.py > /dev/null

# --- entity resolution (Phase 3) -------------------------------------------------------
resolution: $(MANIFEST) | $(DAGSTER_HOME)
	$(DAGSTER) --select 'key:"derived/ingredient_mentions"'
	$(DAGSTER) --select 'key:"staging/stg_ingredient_mentions" or key:"intermediate/int_ingredient_strings"'
	$(DAGSTER) --select 'key:"derived/ingredient_resolution"'
	$(DAGSTER) --select 'key:"intermediate/int_ingredient_resolution"'

parser-check:       ## parser still reproduces the population the gold set was sampled from
	$(PY) scripts/check_parser_freeze.py

gold-verify:        ## check draft gold labels against CosIng + PubChem
	$(PY) scripts/verify_gold_drafts.py

resolve-dev:        ## score the matcher on reviewed dev labels
	$(PY) scripts/run_resolution.py dev

freeze-matcher:     ## hash matcher code + tuned config; unlocks the test split
	$(PY) scripts/freeze_matcher.py

resolve-test:       ## the single final evaluation (refuses unless frozen and unchanged)
	$(PY) scripts/run_resolution.py test

# --- Phase 4: chemical identity, bioactivity evidence, product profiles, explorer ----------
marts: $(MANIFEST) | $(DAGSTER_HOME)
	$(DAGSTER) --select 'key:"derived/nhanes_parent_identity"'
	$(DAGSTER) --select 'key:"marts/*"'

explorer-data:
	$(PY) scripts/export_explorer_data.py > /dev/null

# --- Phase 5: NHANES biomonitoring analysis --------------------------------------------------
nhanes-analytic: $(MANIFEST) | $(DAGSTER_HOME)   ## build the analytic tables (parquet + CSV for R)
	$(DAGSTER) --select 'key:"derived/nhanes_analytic" or key:"derived/nhanes_thyroid"'

detection: nhanes-analytic   ## detection rates -> modelling tiers, fixed BEFORE any outcome model
	$(PY) scripts/exposure_detection.py

r-test:             ## unit checks on the R helpers every model uses (needs no data)
	Rscript r/test_helpers.R

validate:           ## known-answer checks on the survey pipeline
	Rscript r/validate.R

mde:                ## what each model could have detected (reads the result files; seconds)
	Rscript r/mde.R

controls:           ## positive and negative controls through the M1 estimation path
	Rscript r/controls.R

r-models:           ## every fast model script against a synthetic fixture (no data needed)
	Rscript r/test_models.R

permute:            ## is the inference calibrated? refit the grid under the null (~30 min)
	Rscript r/permute.R $(PERMUTATIONS) $(SCHEME)

# The fast half: everything that reads the analytic tables and writes a published number in
# minutes. `analysis` rebuilds those tables first; `analysis-models` assumes they are there,
# which is what `verify` needs so a check of the models is not a rebuild of their input.
analysis: detection ## M1, M3, sensitivities, thyroid arm and the sunscreen deep-dive
	$(MAKE) analysis-models

analysis-models:    ## the same model scripts, against the analytic tables already built
	Rscript r/test_helpers.R
	Rscript r/validate.R
	Rscript r/m1_single.R
	Rscript r/m3_qgcomp.R
	Rscript r/sensitivity.R
	Rscript r/thyroid.R
	Rscript r/sunscreen.R
	Rscript r/mde.R
	Rscript r/controls.R

analysis-slow:      ## M2 and M4; hours, so they have their own target
	Rscript r/m2_wqs.R
	Rscript r/m4_bkmr.R
	$(PY) scripts/bkmr_benchmark.py

bkmr-benchmark:     ## record what a BKMR model costs, which decides its run length
	$(PY) scripts/bkmr_benchmark.py

receipt:            ## record what every published artefact hashes to
	$(PY) scripts/reproducibility.py write

# Re-run every model that writes a published number, then check nothing moved.
#
# The baseline is read from git, not from the working tree. Copying the working tree's own
# phase5.json would make the check self-fulfilling: this target overwrites that file, so a run
# that failed half way through would leave the regenerated numbers behind and the next run would
# compare them with themselves and pass. "Has a committed number drifted" is the question, so the
# committed file is the thing to compare against. The baseline is cleared before it is written,
# never relied on from a previous run, and lives under the git-ignored data/.
PUBLISHED := $(CURDIR)/data/.phase5.baseline.json
verify:             ## re-run the fast half and check every published number is unchanged
	@mkdir -p $(CURDIR)/data
	@rm -f $(PUBLISHED)
	@git show HEAD:docs/evidence/phase5.json > $(PUBLISHED)
	$(MAKE) analysis-models
	$(MAKE) phase5-evidence
	@echo "=== hashes, which only hold on the machine that wrote them ==="
	-$(PY) scripts/reproducibility.py check
	@echo "=== published numbers as committed, which must hold anywhere ==="
	$(PY) scripts/reproducibility.py compare $(PUBLISHED) docs/evidence/phase5.json $(TOLERANCE)
	@rm -f $(PUBLISHED)

phase5-evidence:    ## collect every result into docs/evidence/phase5.json
	$(PY) scripts/phase5_report.py

figures:            ## report figures, drawn from the result files
	$(PY) scripts/make_figures.py

compare:            ## mixture methods side by side (plan section 9)
	$(PY) scripts/compare_methods.py

contraception:      ## exploratory: what a contraceptive does to hormones, as a yardstick
	$(PY) scripts/contraception_flags.py
	Rscript r/contraception.R

explorer: explorer-data  ## build the explorer's data and serve it on :8765
	$(PY) explorer/serve.py

# The copy hosted for anyone to open: the page plus data exported with --public, which leaves
# out what DATA_LICENSE.md does not clear (the California counts). explorer/data/ is untouched.
# Deploy: vercel deploy build/explorer-site --prod --name body-burden-explorer
explorer-site:  ## build the public explorer into build/explorer-site/
	rm -rf build/explorer-site
	mkdir -p build/explorer-site
	cp explorer/index.html explorer/questions.json build/explorer-site/
	$(PY) scripts/export_explorer_data.py --public --out build/explorer-site/data > /dev/null

# One command from raw data to every artefact except the two multi-hour mixture models,
# which have their own target (analysis-slow) because they take hours, not minutes.
all: ingest dbt resolution marts evidence explorer-data nhanes-analytic detection

docs:
	cd dbt && ../.venv/bin/dbt docs generate --profiles-dir . --static

clean:
	rm -rf data/landing dbt/target
