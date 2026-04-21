# Commuting Direction Map

A map visualization of prevailing commute direction as a vector field. Each hex
on the map shows an arrow whose direction and length reflect the dominant
home↔work flow through that area. Toggle between **Morning** (home→work) and
**Evening** (work→home).

Data: [LEHD LODES 8](https://lehd.ces.census.gov/data/#lodes) (US Census Bureau,
origin-destination worker counts), binned into H3 hexagons.

## Repo layout

- `pipeline/` — Python scripts that turn LODES + TIGER block centroids into a
  compact per-hex vector field. Run once per metro; commits JSON output to the
  frontend's `public/data/` directory.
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

Generate data for a region (downloads ~hundreds of MB of LODES + TIGER on
first run; subsequent runs reuse `pipeline/cache/`):

```
make data REGION=sf-bay
```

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

1. Add an entry to `pipeline/regions.py`.
2. `make data REGION=<name>`.
3. Commit the new `web/public/data/<name>/hex-field.json` and the regenerated
   `web/public/data/manifest.json`.

No frontend code changes required.
