#!/usr/bin/env python3
"""Aggregate LODES OD flows into per-hex vector fields, one per LOD.

Input (from pipeline/cache/, produced by download_lodes.py):
  - LODES OD CSVs per state
  - TIGER block shapefiles per state

Output: one packed binary per H3 resolution declared on the Region (see the
HEX_FIELD_* constants below for the byte layout), written as
`hex-field-r{N}.bin` in the output directory. The frontend picks among them
based on zoom.

dir uses math convention (0°=east, 90°=north). mag is the magnitude of the
worker-weighted vector sum. coh ∈ [0, 1] is how unidirectional flows through
the cell are: 1 = all flows parallel, 0 = they cancel out.

Usage:
    ./build_hex_field.py --region sf-bay --out ../web/public/data/sf-bay
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import h3
import numpy as np
import pandas as pd
from pyogrio import read_dataframe
from tqdm import tqdm

from paths import CACHE_DIR
from regions import Region, get_region, state_fips
from resample_routes import expand_routes

ROUTES_DIR = CACHE_DIR / "routes"

# Binary format — kept in lock-step with web/src/hexField.ts.
# Header: magic "CDHF", version, hex_count, h3_resolution (little-endian).
HEX_FIELD_MAGIC = b"CDHF"
HEX_FIELD_VERSION = 1
HEX_FIELD_HEADER = struct.Struct("<4sIII")
HEX_FIELD_RECORD_DTYPE = np.dtype(
    [("h3_id", "<u8"), ("dir", "<f4"), ("mag", "<f4"), ("coh", "<f4")]
)


def load_od_rows(state: str, year: int, county_fips: tuple[str, ...]) -> pd.DataFrame:
    """Read the state's OD CSV and keep only rows inside the region's counties."""
    path = CACHE_DIR / f"{state}_od_main_JT00_{year}.csv.gz"
    if not path.exists():
        raise SystemExit(f"Missing {path}. Run download_lodes.py first.")

    df = pd.read_csv(
        path,
        usecols=["w_geocode", "h_geocode", "S000"],
        dtype={"w_geocode": "string", "h_geocode": "string", "S000": "int32"},
    )

    prefixes = tuple(county_fips)
    in_region = df["h_geocode"].str.startswith(prefixes) & df[
        "w_geocode"
    ].str.startswith(prefixes)
    return df.loc[in_region].reset_index(drop=True)


def load_block_centroids(
    state: str, year: int, county_fips: tuple[str, ...]
) -> pd.DataFrame:
    """Return a DataFrame with columns [geoid, lon, lat] for the region's blocks.

    Uses TIGER's precomputed INTPTLON20 / INTPTLAT20 interior-point attributes
    instead of recomputing centroids from polygon geometry — faster, no CRS
    reprojection needed, and guaranteed to fall inside the block.
    """
    fips = state_fips(state)
    zip_path = CACHE_DIR / f"tl_{year}_{fips}_tabblock20.zip"
    if not zip_path.exists():
        raise SystemExit(f"Missing {zip_path}. Run download_lodes.py first.")

    df = read_dataframe(
        f"zip://{zip_path}",
        columns=["GEOID20", "COUNTYFP20", "INTPTLAT20", "INTPTLON20"],
        read_geometry=False,
    )
    county_suffixes = {c[2:] for c in county_fips if c.startswith(fips)}
    df = df.loc[df["COUNTYFP20"].isin(county_suffixes)]

    return pd.DataFrame(
        {
            "geoid": df["GEOID20"].astype("string"),
            "lat": pd.to_numeric(df["INTPTLAT20"]).to_numpy(dtype="float64"),
            "lon": pd.to_numeric(df["INTPTLON20"]).to_numpy(dtype="float64"),
        }
    )


def attach_coordinates(od: pd.DataFrame, centroids: pd.DataFrame) -> pd.DataFrame:
    """Left-join origin and destination lat/lon onto each OD row."""
    home = centroids.rename(
        columns={"geoid": "h_geocode", "lon": "h_lon", "lat": "h_lat"}
    )
    work = centroids.rename(
        columns={"geoid": "w_geocode", "lon": "w_lon", "lat": "w_lat"}
    )
    joined = od.merge(home, on="h_geocode", how="inner").merge(
        work, on="w_geocode", how="inner"
    )
    return joined


def compute_flow_vectors(df: pd.DataFrame) -> pd.DataFrame:
    """Add mid_lat, mid_lon, and unit vector (ux, uy) per row.

    ux, uy are in a local equirectangular frame: +x = east, +y = north. Scaling
    by cos(lat) is applied to longitude differences so the vector is a true
    compass direction rather than a lon/lat delta.
    """
    mid_lat = 0.5 * (df["h_lat"].to_numpy() + df["w_lat"].to_numpy())
    mid_lon = 0.5 * (df["h_lon"].to_numpy() + df["w_lon"].to_numpy())
    cos_lat = np.cos(np.radians(mid_lat))

    dx = (df["w_lon"].to_numpy() - df["h_lon"].to_numpy()) * cos_lat
    dy = df["w_lat"].to_numpy() - df["h_lat"].to_numpy()
    norm = np.hypot(dx, dy)

    # Drop same-block self-loops — they have no direction. Mask first so the
    # division never sees a zero denominator.
    keep = norm > 0
    norm_k = norm[keep]
    return pd.DataFrame(
        {
            "mid_lat": mid_lat[keep],
            "mid_lon": mid_lon[keep],
            "ux": dx[keep] / norm_k,
            "uy": dy[keep] / norm_k,
            "workers": df["S000"].to_numpy()[keep],
        }
    )


def load_routes(region_name: str, year: int) -> pd.DataFrame:
    """Read routed tract-pair polylines produced by `route_tract_pairs.py`.

    Returns a DataFrame with columns `polyline` (list of [lat, lon] pairs) and
    `workers` (float, pre-summed over block pairs sharing the same tract pair).
    """
    path = ROUTES_DIR / f"{region_name}-{year}.parquet"
    if not path.exists():
        raise SystemExit(
            f"Missing {path}. Run `make route REGION={region_name}` first."
        )
    return pd.read_parquet(path)


def assign_hex_columns(
    df: pd.DataFrame, resolutions: tuple[int, ...]
) -> pd.DataFrame:
    """Bin midpoints at every resolution; one `hex_r{N}` column per LOD.

    H3 cells at the finest resolution are computed once via latlng_to_cell;
    coarser tiers are derived with cell_to_parent, which is far cheaper than
    re-projecting at each level.
    """
    finest = max(resolutions)
    lats = df["mid_lat"].to_numpy()
    lons = df["mid_lon"].to_numpy()
    fine = [
        h3.latlng_to_cell(float(lat), float(lon), finest)
        for lat, lon in tqdm(
            zip(lats, lons),
            total=len(lats),
            desc=f"H3 binning r{finest}",
            disable=None,
        )
    ]
    out = df.copy()
    for r in resolutions:
        out[f"hex_r{r}"] = (
            fine if r == finest else [h3.cell_to_parent(c, r) for c in fine]
        )
    return out


def partial_sums_at(df: pd.DataFrame, resolution: int) -> pd.DataFrame:
    """Group per-row flows into per-hex (wx, wy, w) sums at one resolution.

    Reads from the `hex_r{resolution}` column produced by
    `assign_hex_columns`. The sums are additive across batches, which is what
    makes streaming aggregation possible — see `aggregate_routes_streaming`.
    """
    w = df["workers"].to_numpy()
    weighted = pd.DataFrame(
        {
            "hex_id": df[f"hex_r{resolution}"].to_numpy(),
            "wx": w * df["ux"].to_numpy(),
            "wy": w * df["uy"].to_numpy(),
            "w": w,
        }
    )
    return weighted.groupby("hex_id", as_index=False).sum()


def hex_field_from_sums(grouped: pd.DataFrame) -> pd.DataFrame:
    """Turn per-hex (wx, wy, w) sums into (direction, magnitude, coherence)."""
    sum_x = grouped["wx"].to_numpy()
    sum_y = grouped["wy"].to_numpy()
    total_workers = grouped["w"].to_numpy()
    magnitude = np.hypot(sum_x, sum_y)
    # Avoid divide-by-zero for hexes where flows exactly cancel.
    with np.errstate(divide="ignore", invalid="ignore"):
        coherence = np.where(total_workers > 0, magnitude / total_workers, 0.0)
    direction_deg = np.degrees(np.arctan2(sum_y, sum_x))

    return pd.DataFrame(
        {
            "hex_id": grouped["hex_id"],
            "direction": direction_deg,
            "magnitude": magnitude,
            "coherence": coherence,
        }
    )


def aggregate_flows(
    flows: pd.DataFrame, resolutions: tuple[int, ...]
) -> dict[int, pd.DataFrame]:
    """Bin in-memory flows at each resolution and return one hex field per LOD.

    Convenience composition for the midpoint binning path, which fits the
    whole table in memory in a single pass.
    """
    binned = assign_hex_columns(flows, resolutions)
    return {r: hex_field_from_sums(partial_sums_at(binned, r)) for r in resolutions}


def aggregate_routes_streaming(
    routes: pd.DataFrame,
    resolutions: tuple[int, ...],
    chunk_size: int = 20_000,
) -> dict[int, pd.DataFrame]:
    """Expand + hex-bin + aggregate routes in chunks, at every resolution.

    Each chunk of N routes expands into roughly N × samples_per_route rows
    (~200 for a Bay-scale metro at STEP_M=100). Materializing all of them
    at once OOMs on metros the size of LA CSA. Instead, expand a chunk, bin
    it at every resolution, reduce to per-hex partial sums, drop the
    intermediate, and only concat the small partials at the end.
    """
    partials: dict[int, list[pd.DataFrame]] = {r: [] for r in resolutions}
    n = len(routes)
    for start in tqdm(
        range(0, n, chunk_size),
        desc="route chunks",
        disable=None,
    ):
        chunk = routes.iloc[start : start + chunk_size]
        flows = expand_routes(chunk)
        binned = assign_hex_columns(flows, resolutions)
        for r in resolutions:
            partials[r].append(partial_sums_at(binned, r))

    return {
        r: hex_field_from_sums(
            pd.concat(parts, ignore_index=True)
            .groupby("hex_id", as_index=False)
            .sum()
        )
        for r, parts in partials.items()
    }


def write_hex_field_binary(
    hexes: pd.DataFrame,
    *,
    h3_resolution: int,
    out_path: Path,
) -> None:
    """Serialize `hexes` to the packed binary format at `out_path`.

    `hexes` must have columns hex_id (str, 15-char hex), direction, magnitude,
    coherence. h3 cell IDs are converted to u64 via base-16 parse.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)

    header = HEX_FIELD_HEADER.pack(
        HEX_FIELD_MAGIC, HEX_FIELD_VERSION, len(hexes), h3_resolution
    )

    records = np.empty(len(hexes), dtype=HEX_FIELD_RECORD_DTYPE)
    records["h3_id"] = np.fromiter(
        (int(h, 16) for h in hexes["hex_id"]), dtype="<u8", count=len(hexes)
    )
    records["dir"] = hexes["direction"].to_numpy(dtype="<f4")
    records["mag"] = hexes["magnitude"].to_numpy(dtype="<f4")
    records["coh"] = hexes["coherence"].to_numpy(dtype="<f4")

    with out_path.open("wb") as f:
        f.write(header)
        f.write(records.tobytes())
    print(f"Wrote {len(hexes)} hexes → {out_path} ({out_path.stat().st_size:,} bytes)")


def update_manifest(
    manifest_path: Path,
    region_name: str,
    region: Region,
    lods: list[tuple[int, str]],
) -> None:
    """Merge this region into the frontend manifest with per-LOD data paths."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    entries: dict = {}
    if manifest_path.exists():
        with manifest_path.open() as f:
            loaded = json.load(f)
        entries = {r["id"]: r for r in loaded.get("regions", [])}

    entries[region_name] = {
        "id": region_name,
        "label": region.label,
        "bbox": list(region.bbox),
        # Paths are relative to the manifest (which lives under /data/); the
        # frontend prepends DATA_ROOT to reach them. LODs are listed
        # finest-first so default rendering hits the highest-detail tier.
        "lods": [{"resolution": r, "data": data} for r, data in lods],
    }

    ordered = sorted(entries.values(), key=lambda r: r["label"])
    with manifest_path.open("w") as f:
        json.dump({"regions": ordered}, f, indent=2)
    print(f"Updated manifest: {manifest_path}")


def run(region_name: str, out_dir: Path, year: int, binning: str) -> None:
    region = get_region(region_name)
    # Finest-first so the manifest entries roll out in render-order.
    resolutions = tuple(sorted(region.h3_resolutions, reverse=True))

    if binning == "route":
        print(f"Loading routes parquet for {region_name}")
        routes = load_routes(region_name, year)
        print(f"  {len(routes):,} routed tract-pairs")
        # Stream the expansion + binning per-chunk so peak memory stays
        # bounded by chunk size rather than total resampled rows (~700M on
        # an LA-sized metro would otherwise OOM).
        hexes_by_res = aggregate_routes_streaming(routes, resolutions)
    elif binning == "midpoint":
        per_state_vectors: list[pd.DataFrame] = []
        for state in region.states:
            print(f"[{state}] loading OD rows")
            od = load_od_rows(state, year, region.county_fips)
            print(f"[{state}]   {len(od):,} rows after county filter")

            print(f"[{state}] loading block centroids")
            centroids = load_block_centroids(state, year, region.county_fips)
            print(f"[{state}]   {len(centroids):,} blocks")

            joined = attach_coordinates(od, centroids)
            print(f"[{state}]   {len(joined):,} rows after centroid join")

            per_state_vectors.append(compute_flow_vectors(joined))

        flows = pd.concat(per_state_vectors, ignore_index=True)
        print(f"Total directional flows: {len(flows):,}")
        hexes_by_res = aggregate_flows(flows, resolutions)
    else:
        raise SystemExit(f"Unknown binning mode: {binning!r}")

    lod_entries: list[tuple[int, str]] = []
    for resolution in resolutions:
        out_path = out_dir / f"hex-field-r{resolution}.bin"
        write_hex_field_binary(
            hexes_by_res[resolution],
            h3_resolution=resolution,
            out_path=out_path,
        )
        # Manifest paths are relative to the manifest, which lives in /data/.
        lod_entries.append((resolution, f"{region_name}/{out_path.name}"))

    manifest_path = out_dir.parent / "manifest.json"
    update_manifest(manifest_path, region_name, region, lod_entries)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument(
        "--out",
        required=True,
        type=Path,
        help="Output directory; one binary per resolution is written inside.",
    )
    parser.add_argument("--year", type=int, default=2022)
    parser.add_argument(
        "--binning",
        choices=("route", "midpoint"),
        default="route",
        help="route: use OSRM polylines (needs make route first). "
        "midpoint: crow-flies midpoint, faster dev path.",
    )
    args = parser.parse_args(argv)
    run(args.region, args.out.resolve(), args.year, args.binning)
    return 0


if __name__ == "__main__":
    sys.exit(main())
