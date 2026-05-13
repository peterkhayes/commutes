# Commuting Direction Map — task runner.
#
# Run `make` (or `make help`) for a summary. Override REGION / YEAR on the
# command line, e.g. `make data REGION=sf-bay YEAR=2022`.

REGION  ?= sf-bay
YEAR    ?= 2022
HEX     ?=
TOP     ?= 15
BINNING ?= route
PYTHON  ?= pipeline/.venv/bin/python
PIP     ?= pipeline/.venv/bin/pip
DATA_OUT = web/public/data/$(REGION)/hex-field.bin

# OSM_DATA_DIR controls where PBFs + .osrm.* artifacts live. Defaults to
# pipeline/cache/osm; override to point at an external drive. pipeline/paths.py
# reads the same env var.
OSM_DATA_DIR ?= pipeline/cache/osm
OSRM_PROFILE ?= /opt/homebrew/share/osrm/profiles/car.lua
# Port 5000 is taken by macOS Control Center / AirPlay Receiver, so default
# to 5001. Override with OSRM_PORT=... if something else conflicts.
OSRM_PORT    ?= 5001
OSRM_PID      = $(OSM_DATA_DIR)/osrm-routed.pid
OSRM_LOG      = $(OSM_DATA_DIR)/osrm-routed.log
export OSM_DATA_DIR

.DEFAULT_GOAL := help

.PHONY: help \
        install install-pipeline install-web \
        download build-data data inspect \
        osm-prepare osrm-preprocess osrm-up osrm-down osrm-wait route osm-clean \
        dev build preview typecheck test test-pipeline test-web \
        clean clean-cache clean-all

help:
	@echo "Commuting Direction Map — available targets:"
	@echo ""
	@echo "  install            install both pipeline (venv) and web (npm) deps"
	@echo "  install-pipeline   create pipeline/.venv and pip install requirements"
	@echo "  install-web        npm ci in web/"
	@echo ""
	@echo "  data               full pipeline: download → route → build-data"
	@echo "  download           download LODES + TIGER for REGION"
	@echo "  build-data         aggregate cached data into hex-field.bin"
	@echo "  inspect            break down flows for a hex — needs HEX=<h3id>"
	@echo ""
	@echo "  osm-prepare        download + clip OSM PBF for REGION"
	@echo "  osrm-preprocess    osrm-extract + partition + customize"
	@echo "  osrm-up            start osrm-routed in the background"
	@echo "  osrm-down          stop the background osrm-routed"
	@echo "  route              query OSRM for every tract-pair"
	@echo "  osm-clean          remove .osrm.* (keep PBF + routes parquet)"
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
	@echo "Variables: REGION=$(REGION)  YEAR=$(YEAR)  BINNING=$(BINNING)  OSM_DATA_DIR=$(OSM_DATA_DIR)"

# --- install ---------------------------------------------------------------

install: install-pipeline install-web

install-pipeline:
	python3 -m venv pipeline/.venv
	$(PIP) install -U pip
	$(PIP) install -r pipeline/requirements.txt

install-web:
	cd web && npm install --no-fund --no-audit

# --- data pipeline ---------------------------------------------------------

data: download osm-prepare osrm-preprocess osrm-up osrm-wait route osrm-down build-data

download:
	$(PYTHON) pipeline/download_lodes.py --region $(REGION) --year $(YEAR)

build-data:
	$(PYTHON) pipeline/build_hex_field.py --region $(REGION) --year $(YEAR) --binning $(BINNING) --out $(DATA_OUT)

inspect:
	@if [ -z "$(HEX)" ]; then echo "Set HEX=<h3 cell id>, e.g. make inspect HEX=87283090dffffff"; exit 2; fi
	$(PYTHON) pipeline/inspect_hex.py --region $(REGION) --year $(YEAR) --hex $(HEX) --top $(TOP)

# --- OSM / OSRM ------------------------------------------------------------

osm-prepare:
	$(PYTHON) pipeline/osm_prepare.py --region $(REGION)

# osrm-extract/partition/customize write sibling files next to the input PBF.
# MLD algorithm — matches the --algorithm mld flag used by osrm-routed.
osrm-preprocess:
	@test -f $(OSM_DATA_DIR)/$(REGION).osm.pbf || (echo "Missing $(OSM_DATA_DIR)/$(REGION).osm.pbf — run osm-prepare first" && exit 2)
	osrm-extract -p $(OSRM_PROFILE) $(OSM_DATA_DIR)/$(REGION).osm.pbf
	osrm-partition $(OSM_DATA_DIR)/$(REGION).osrm
	osrm-customize $(OSM_DATA_DIR)/$(REGION).osrm

# Spawn osrm-routed in the background; PID file + log live alongside the
# .osrm files. Re-entrant: if a live PID already matches, skip.
osrm-up:
	@if [ -f $(OSRM_PID) ] && kill -0 $$(cat $(OSRM_PID)) 2>/dev/null; then \
	  echo "osrm-routed already running (pid $$(cat $(OSRM_PID)))"; \
	else \
	  nohup osrm-routed --algorithm mld --port $(OSRM_PORT) $(OSM_DATA_DIR)/$(REGION).osrm > $(OSRM_LOG) 2>&1 & \
	  echo $$! > $(OSRM_PID); \
	  echo "started osrm-routed (pid $$(cat $(OSRM_PID))) — log: $(OSRM_LOG)"; \
	fi

osrm-down:
	@if [ -f $(OSRM_PID) ]; then \
	  pid=$$(cat $(OSRM_PID)); \
	  kill $$pid 2>/dev/null && echo "stopped osrm-routed (pid $$pid)" || echo "no live pid $$pid"; \
	  rm -f $(OSRM_PID); \
	else echo "no PID file at $(OSRM_PID)"; fi

# Block until OSRM answers a route request. Gives `make data` a clean handoff
# between osrm-up and route when osrm-routed needs a few seconds to mmap a
# large .osrm file.
osrm-wait:
	@echo "Waiting for OSRM on localhost:$(OSRM_PORT)..."
	@for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do \
	  curl -fs "http://localhost:$(OSRM_PORT)/route/v1/driving/-122.42,37.77;-122.39,37.79" > /dev/null 2>&1 && echo "  ready." && exit 0; \
	  sleep 1; \
	done; \
	echo "OSRM did not become ready within 30s (check $(OSRM_LOG))" && exit 1

route:
	$(PYTHON) pipeline/route_tract_pairs.py --region $(REGION) --year $(YEAR) --osrm http://localhost:$(OSRM_PORT)

osm-clean:
	rm -f $(OSM_DATA_DIR)/$(REGION).osrm*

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
	$(PYTHON) pipeline/tests/test_resample_routes.py

test-web:
	cd web && npm run test

# --- cleanup ---------------------------------------------------------------

clean:
	rm -rf web/dist web/node_modules/.vite

clean-cache:
	rm -rf pipeline/cache

clean-all: clean clean-cache
	rm -rf web/node_modules pipeline/.venv
