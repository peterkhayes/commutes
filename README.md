# Commuting Direction Map

A map visualization of prevailing commute direction as a vector field. Each hex
on the map shows an arrow whose direction and length reflect the dominant
home↔work flow through that area. Toggle between **Morning** (home→work) and
**Evening** (work→home).

Data: [LEHD LODES 8](https://lehd.ces.census.gov/data/#lodes) (US Census Bureau,
origin-destination worker counts), binned into H3 hexagons.

## Repo layout

- `pipeline/` — Python scripts that turn LODES + TIGER block centroids into a
  compact per-hex vector field. Routes each OD pair through OSRM so arrows
  land on actual roads/bridges instead of crow-flies midpoints. Run once per
  metro; commits binary output to the frontend's `public/data/` directory.
- `web/` — Vite + TypeScript static site. MapLibre basemap, deck.gl `IconLayer`
  arrows. Deployed to GitHub Pages via the workflow in `.github/workflows/`.

See `pipeline/README.md` and `web/README.md` for per-component instructions.

## Quickstart

All common tasks are wrapped by the top-level `Makefile`. Run `make` for a
list of targets.

First-time setup (creates the Python venv and installs npm deps):

```
make install
```

Generate data for a region. `make data` chains LODES download → OSM clip →
OSRM preprocess + routing → hex aggregation. Needs `brew install osrm-backend
osmium-tool` for the routing steps. Three dev tiers make the inner loop cheap:

```
make data REGION=sf-only      # ~30 sec routing, ~80 MB OSRM — plumbing check
make data REGION=sf-east-bay  # ~5 min, validates Bay Bridge arrows
make data REGION=sf-bay       # full metro, ~1 hr on first run
```

First-run downloads total ~1 GB (LODES + TIGER + California Geofabrik PBF);
all cached and reused thereafter. Set `OSM_DATA_DIR=/mnt/ext/osm` to put OSRM
artifacts (hundreds of MB per metro) on an external drive.

`make data REGION=... BINNING=midpoint` skips OSRM and uses crow-flies
midpoints — a fast dev path for checking upstream OD data.

Run the frontend against the committed data:

```
make dev
```

Production build + preview:

```
make build
make preview
```

## Adding a new metro

1. Add an entry to `pipeline/regions.py` (counties, bbox, Geofabrik
   `osm_source` slug).
2. `make data REGION=<name>`.
3. Commit the new `web/public/data/<name>/hex-field.bin` and the regenerated
   `web/public/data/manifest.json`.

No frontend code changes required.
