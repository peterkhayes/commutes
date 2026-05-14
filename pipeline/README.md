# Pipeline

Offline scripts that turn raw LODES + TIGER data into a compact per-H3-hex
vector field binary for the frontend.

## Setup

```
make install-pipeline
brew install osrm-backend osmium-tool
```

`osrm-backend` provides `osrm-extract / partition / customize / routed` and
`osmium-tool` provides `osmium` — all used by the routing steps.

Prefer driving the pipeline via the top-level `Makefile`; its targets wire up
the venv and default paths. Direct `./script.py` invocation still works for
development if the venv is activated.

## Quick start

```
make data REGION=sf-only     # fast dev tier (~30 sec routing)
make data REGION=sf-east-bay # artifact validation (~5 min)
make data REGION=sf-bay      # full run (~1 hour)
```

`make data` chains:
`download → osm-prepare → osrm-preprocess → osrm-up → route → osrm-down → build-data`.

Each step is idempotent: cached files in `$PIPELINE_CACHE_DIR` (default
`pipeline/cache/`) and `$OSM_DATA_DIR` (default `pipeline/cache/osm/`) are
reused across runs.

## Road-routed binning

Each OD pair is bound to the actual driving polyline between origin and
destination tracts, then resampled every 100 m. Arrows land on bridges and
freeways instead of the crow-flies midpoint — crucial for cross-bay commutes
whose midpoint falls in open water.

Pipeline stages:

1. **`download_lodes.py`** — fetch LODES OD CSVs + TIGER block shapefiles.
2. **`osm_prepare.py`** — download the Geofabrik regional extract
   (e.g. `california-latest.osm.pbf`) and clip it to the region's bbox via
   `osmium`.
3. **`osrm-preprocess`** (Makefile) — run `osrm-extract / partition /
   customize` on the clipped PBF, producing `.osrm.*` artifacts.
4. **`osrm-up` / `osrm-down`** — start/stop `osrm-routed` in the background
   on localhost:5001 (PID file + log under `$OSM_DATA_DIR/`; override with
   `OSRM_PORT=...` — 5000 collides with macOS AirPlay Receiver).
5. **`route_tract_pairs.py`** — dedup OD rows to unique (home tract,
   work tract) pairs, query OSRM concurrently (httpx async), and write
   polylines + summed workers to `cache/routes/{region}-{year}.parquet`.
6. **`build_hex_field.py --binning route`** — load the routes parquet,
   resample every polyline into (sample, tangent) rows
   (`resample_routes.py`), hex-bin at each H3 resolution declared on the
   Region, and write one `hex-field-r{N}.bin` per LOD into the region's
   data directory. The finest cell IDs are computed once via
   `h3.latlng_to_cell` and coarser tiers derived with `cell_to_parent`.

`--binning midpoint` stays available as a fast path that skips OSRM entirely
and uses the original crow-flies midpoint — useful for sanity-checking the
upstream OD data without waiting on routing.

## Disk + external drives

- `$PIPELINE_CACHE_DIR` — LODES + TIGER downloads + routes parquet.
- `$OSM_DATA_DIR` — Geofabrik PBFs and OSRM preprocessed artifacts
  (hundreds of MB per metro, ~1 GB for `sf-bay`).

Set either to a path on an external drive if local disk is tight. The
Makefile exports `OSM_DATA_DIR` so child processes (`osrm-extract` etc.) and
direct `./script.py` invocations see the same location.

## Output schema

One `hex-field-r{N}.bin` per H3 resolution declared on the Region, packed
little-endian. The frontend manifest's `lods` array points at each file;
zoom level picks which one to render.

```
header: magic="CDHF" (4B) | version=u32 | hex_count=u32 | h3_resolution=u32   (16 B)
record: h3_id=u64 | dir=f32 (deg) | mag=f32 | coh=f32                         (20 B each)
```

- `dir` — math convention (0° = east, 90° = north), home→work direction.
  The frontend negates it for the evening toggle.
- `mag` — magnitude of the worker-weighted vector sum (flow volume proxy).
- `coh` — `mag / Σ workers` in the hex: 1 = all flows parallel, 0 = they
  cancel. Used to fade arrows in mixed-flow cells.

Round-tripped against `web/src/hexField.ts` by `tests/test_hex_field_io.py`.

## Adding a new metro

1. Add a `Region` entry in `regions.py` with `states`, `county_fips`, `bbox`,
   `h3_resolutions` (tuple of resolutions to bin at, finest-first; see the
   existing regions for the default ladder), `label`, and `osm_source`
   (Geofabrik slug, e.g. `california`, `us-northeast`).
2. `make data REGION=<name>`.

No other changes required.
