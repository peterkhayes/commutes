# Pipeline

Offline scripts that turn raw LODES + TIGER data into a compact per-H3-hex
vector field JSON for the frontend.

## Setup

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```
./download_lodes.py --region sf-bay
./build_hex_field.py --region sf-bay --out ../web/public/data/sf-bay/hex-field.json
```

`download_lodes.py` is idempotent — already-present files in `cache/` are
skipped. The cache is gitignored; regenerating it is a one-time cost per state.

`build_hex_field.py` additionally updates
`web/public/data/manifest.json` so the frontend's region dropdown picks up the
new region without any frontend code changes.

## Output schema

`hex-field.json`:

```
{
  "region": "sf-bay",
  "h3_resolution": 7,
  "generated_at": "YYYY-MM-DD",
  "source": "LODES8 2022",
  "hexes": [
    { "h": "<H3 cell id>", "dir": <degrees>, "mag": <workers>, "coh": <0..1> }
  ]
}
```

- `dir` is in degrees, math convention (0° = east, 90° = north). It encodes
  home→work direction — the frontend negates it for the evening toggle.
- `mag` is the magnitude of the worker-weighted vector sum — a raw flow-volume
  indicator.
- `coh` is the ratio `mag / Σ workers` for the hex. Close to 1 means nearly all
  flows point the same way; close to 0 means they cancel out. Used to fade
  arrows in mixed-flow cells.

## Adding a new metro

Add a `Region` entry to `regions.py`, then rerun both scripts with
`--region <name>`. No other changes required.
