#!/usr/bin/env python3
"""Route each unique tract-pair through OSRM and write polylines to Parquet.

Reduces LODES's block-level OD table to one row per (home tract, work tract),
queries a local OSRM instance for each driving polyline, and caches the
results at cache/routes/{region}-{year}.parquet. `build_hex_field.py` in
route mode consumes this file via `load_routes`.

Why tract dedup: block-pair dedup leaves ~3M routes for the Bay; truncating
GEOIDs 15 → 11 digits collapses this by ~10× while keeping endpoints within
~500 m of the block centroid — well under the H3 res-8 cell size.

Usage:
    ./route_tract_pairs.py --region sf-bay [--year 2022] [--osrm http://localhost:5000]
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

import httpx
import pandas as pd
from tqdm import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_hex_field import ROUTES_DIR, attach_coordinates, load_block_centroids, load_od_rows  # noqa: E402
from regions import get_region  # noqa: E402

OSRM_URL_DEFAULT = "http://localhost:5000"
CONCURRENCY = 16
REQUEST_TIMEOUT_S = 10.0


def tract_pair_flows(region_name: str, year: int) -> pd.DataFrame:
    """Collapse block-level OD rows into one row per (home tract, work tract).

    Endpoint coordinates are the worker-weighted mean of the block centroids
    within each tract — i.e. the flow-weighted representative point. Same-tract
    self-loops are dropped (no direction).

    Returns columns: h_tract, w_tract, h_lat, h_lon, w_lat, w_lon, workers.
    """
    region = get_region(region_name)
    per_state: list[pd.DataFrame] = []
    for state in region.states:
        od = load_od_rows(state, year, region.county_fips)
        centroids = load_block_centroids(state, year, region.county_fips)
        per_state.append(attach_coordinates(od, centroids))
    df = pd.concat(per_state, ignore_index=True)

    df["h_tract"] = df["h_geocode"].str[:11]
    df["w_tract"] = df["w_geocode"].str[:11]
    w = df["S000"].astype("float64")

    weighted = pd.DataFrame(
        {
            "h_tract": df["h_tract"],
            "w_tract": df["w_tract"],
            "h_lat_w": df["h_lat"] * w,
            "h_lon_w": df["h_lon"] * w,
            "w_lat_w": df["w_lat"] * w,
            "w_lon_w": df["w_lon"] * w,
            "workers": w,
        }
    )
    grouped = weighted.groupby(["h_tract", "w_tract"], as_index=False).sum()
    grouped = grouped.loc[grouped["h_tract"] != grouped["w_tract"]].reset_index(drop=True)

    total = grouped["workers"].to_numpy()
    return pd.DataFrame(
        {
            "h_tract": grouped["h_tract"],
            "w_tract": grouped["w_tract"],
            "h_lat": grouped["h_lat_w"].to_numpy() / total,
            "h_lon": grouped["h_lon_w"].to_numpy() / total,
            "w_lat": grouped["w_lat_w"].to_numpy() / total,
            "w_lon": grouped["w_lon_w"].to_numpy() / total,
            "workers": total,
        }
    )


async def _fetch_route(
    client: httpx.AsyncClient,
    osrm_url: str,
    h_lon: float,
    h_lat: float,
    w_lon: float,
    w_lat: float,
) -> list[list[float]] | None:
    """Return polyline as [[lat, lon], ...], or None on routing failure."""
    url = f"{osrm_url}/route/v1/driving/{h_lon},{h_lat};{w_lon},{w_lat}"
    try:
        # overview=simplified — Douglas-Peucker simplification that keeps the
        # road's shape but drops redundant inline vertices. We resample every
        # 100 m anyway, so full-resolution geometry is wasted parquet bytes.
        r = await client.get(
            url, params={"geometries": "geojson", "overview": "simplified"}
        )
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError):
        return None
    if data.get("code") != "Ok" or not data.get("routes"):
        return None
    # OSRM GeoJSON gives [lon, lat]; downstream resampling expects [lat, lon].
    return [[c[1], c[0]] for c in data["routes"][0]["geometry"]["coordinates"]]


async def _route_all(
    pairs: pd.DataFrame, osrm_url: str, concurrency: int, timeout: float
) -> list[list[list[float]] | None]:
    sem = asyncio.Semaphore(concurrency)
    pbar = tqdm(total=len(pairs), desc="OSRM", disable=None)

    async with httpx.AsyncClient(timeout=timeout) as client:
        async def one(h_lon: float, h_lat: float, w_lon: float, w_lat: float):
            async with sem:
                result = await _fetch_route(client, osrm_url, h_lon, h_lat, w_lon, w_lat)
            pbar.update(1)
            return result

        tasks = [
            one(row.h_lon, row.h_lat, row.w_lon, row.w_lat)
            for row in pairs.itertuples(index=False)
        ]
        try:
            return await asyncio.gather(*tasks)
        finally:
            pbar.close()


def run(region_name: str, year: int, osrm_url: str, concurrency: int) -> None:
    print(f"Aggregating OD rows into tract-pairs for {region_name}")
    pairs = tract_pair_flows(region_name, year)
    print(f"  {len(pairs):,} unique tract-pairs ({pairs['workers'].sum():,.0f} workers)")

    print(f"Routing via {osrm_url} (concurrency={concurrency})")
    polylines = asyncio.run(
        _route_all(pairs, osrm_url, concurrency, REQUEST_TIMEOUT_S)
    )

    failures = sum(1 for p in polylines if p is None)
    if failures:
        frac = failures / len(polylines)
        print(f"  {failures:,} routing failures ({frac:.1%})")
        if frac > 0.05:
            raise SystemExit(
                f"Routing failure rate {frac:.1%} exceeds 5% — check OSRM health."
            )

    out = pd.DataFrame(
        {
            "h_tract": pairs["h_tract"],
            "w_tract": pairs["w_tract"],
            "workers": pairs["workers"],
            "polyline": polylines,
        }
    )
    out = out.loc[out["polyline"].notna()].reset_index(drop=True)

    ROUTES_DIR.mkdir(parents=True, exist_ok=True)
    path = ROUTES_DIR / f"{region_name}-{year}.parquet"
    out.to_parquet(path, engine="pyarrow", index=False)
    print(f"Wrote {len(out):,} routed tract-pairs → {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument("--year", type=int, default=2022)
    parser.add_argument("--osrm", default=OSRM_URL_DEFAULT)
    parser.add_argument("--concurrency", type=int, default=CONCURRENCY)
    args = parser.parse_args(argv)
    run(args.region, args.year, args.osrm, args.concurrency)
    return 0


if __name__ == "__main__":
    sys.exit(main())
