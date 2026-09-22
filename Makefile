# body-burden: one command rebuilds everything from public raw data.
#   make setup   create the pinned environment
#   make all     download raw data, validate contracts, build + test the warehouse, write evidence
SHELL := /bin/bash
PY := .venv/bin/python
export DAGSTER_HOME := $(CURDIR)/.dagster
export BODY_BURDEN_DATA := $(CURDIR)/data
DAGSTER := .venv/bin/dagster asset materialize -m body_burden.defs
TODAY := $(shell date -u +%F)

# Dagster refuses to start unless its home folder exists; it is git-ignored, so create it.
$(DAGSTER_HOME):
	mkdir -p $@

.PHONY: setup embedding lock dbt-manifest lint typecheck test check ingest ingest-nhanes ingest-static ingest-snapshots dbt evidence all docs clean \
	resolution marts explorer-data parser-check gold-verify resolve-dev freeze-matcher resolve-test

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
	$(DAGSTER) --select 'key:"seeds/*" or key:"staging/*" or key:"intermediate/*"'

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

all: ingest dbt resolution marts evidence explorer-data

docs:
	cd dbt && ../.venv/bin/dbt docs generate --profiles-dir . --static

clean:
	rm -rf data/landing dbt/target
