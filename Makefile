# Commuting Direction Map — task runner.
#
# Run `make` (or `make help`) for a summary. Override REGION / YEAR on the
# command line, e.g. `make data REGION=sf-bay YEAR=2022`.

REGION ?= sf-bay
YEAR   ?= 2022
HEX    ?=
TOP    ?= 15
PYTHON ?= pipeline/.venv/bin/python
PIP    ?= pipeline/.venv/bin/pip
DATA_OUT = web/public/data/$(REGION)/hex-field.bin

.DEFAULT_GOAL := help

.PHONY: help \
        install install-pipeline install-web \
        download build-data data inspect \
        dev build preview typecheck test test-pipeline test-web \
        clean clean-cache clean-all

help:
	@echo "Commuting Direction Map — available targets:"
	@echo ""
	@echo "  install            install both pipeline (venv) and web (npm) deps"
	@echo "  install-pipeline   create pipeline/.venv and pip install requirements"
	@echo "  install-web        npm ci in web/"
	@echo ""
	@echo "  data               download + build-data for REGION (default: $(REGION))"
	@echo "  download           download LODES + TIGER for REGION"
	@echo "  build-data         aggregate cached data into hex-field.json"
	@echo "  inspect            break down flows for a hex — needs HEX=<h3id>"
	@echo ""
	@echo "  dev                start the web dev server"
	@echo "  build              production build of the web app"
	@echo "  preview            preview the production build"
	@echo "  typecheck          run tsc -b on web/"
	@echo "  test               run pipeline + web test suites"
	@echo ""
	@echo "  clean              remove web build output"
	@echo "  clean-cache        remove pipeline/cache/ (LODES + TIGER downloads)"
	@echo "  clean-all          clean + clean-cache + remove installed deps"
	@echo ""
	@echo "Variables: REGION=$(REGION)  YEAR=$(YEAR)"

# --- install ---------------------------------------------------------------

install: install-pipeline install-web

install-pipeline:
	python3 -m venv pipeline/.venv
	$(PIP) install -U pip
	$(PIP) install -r pipeline/requirements.txt

install-web:
	cd web && npm install --no-fund --no-audit

# --- data pipeline ---------------------------------------------------------

data: download build-data

download:
	$(PYTHON) pipeline/download_lodes.py --region $(REGION) --year $(YEAR)

build-data:
	$(PYTHON) pipeline/build_hex_field.py --region $(REGION) --year $(YEAR) --out $(DATA_OUT)

inspect:
	@if [ -z "$(HEX)" ]; then echo "Set HEX=<h3 cell id>, e.g. make inspect HEX=87283090dffffff"; exit 2; fi
	$(PYTHON) pipeline/inspect_hex.py --region $(REGION) --year $(YEAR) --hex $(HEX) --top $(TOP)

# --- web -------------------------------------------------------------------

dev:
	cd web && npm run dev

build:
	cd web && npm run build

preview:
	cd web && npm run preview

typecheck:
	cd web && npm run typecheck

test: test-pipeline test-web

test-pipeline:
	$(PYTHON) pipeline/tests/test_hex_field_io.py

test-web:
	cd web && npm run test

# --- cleanup ---------------------------------------------------------------

clean:
	rm -rf web/dist web/node_modules/.vite

clean-cache:
	rm -rf pipeline/cache

clean-all: clean clean-cache
	rm -rf web/node_modules pipeline/.venv
