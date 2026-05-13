#!/usr/bin/env python3
"""Break down the flows contributing to a single hex.

Useful for spot-checking the vector field: given a hex id, lists the top
origin→destination county pairs (with worker counts) whose midpoint lands in
that cell, so you can see whether a surprising arrow is driven by real local
flows or by a geometric artifact of long-distance pairs that happen to pass
through the hex's midpoint.

Usage:
    ./inspect_hex.py --region sf-bay --hex 87283090dffffff [--top 15]
"""

from __future__ import annotations

import argparse
import sys

import h3
import numpy as np
import pandas as pd

from build_hex_field import (
    attach_coordinates,
    compute_flow_vectors,
    load_block_centroids,
    load_od_rows,
)
from regions import Region, get_region

# 5-digit county FIPS → human-readable name for common Bay Area counties.
# Extend as needed; falls back to the raw FIPS code if missing.
COUNTY_NAMES: dict[str, str] = {
    "06001": "Alameda",
    "06013": "Contra Costa",
    "06037": "Los Angeles",
    "06041": "Marin",
    "06055": "Napa",
    "06059": "Orange",
    "06065": "Riverside",
    "06071": "San Bernardino",
    "06075": "San Francisco",
    "06081": "San Mateo",
    "06085": "Santa Clara",
    "06095": "Solano",
    "06097": "Sonoma",
    "06111": "Ventura",
}


def county_name(geoid: str) -> str:
    return COUNTY_NAMES.get(geoid[:5], geoid[:5])


def compute_hex_flows(region: Region, year: int, hex_id: str) -> pd.DataFrame:
    """Return the OD rows whose midpoint falls in `hex_id`, with direction."""
    resolution = h3.get_resolution(hex_id)

    per_state: list[pd.DataFrame] = []
    for state in region.states:
        od = load_od_rows(state, year, region.county_fips)
        centroids = load_block_centroids(state, year, region.county_fips)
        joined = attach_coordinates(od, centroids)

        # We need the raw GEOIDs for the county breakdown, so do our own
        # per-row lat/lon + hex assignment (compute_flow_vectors drops them).
        flows = compute_flow_vectors(joined).reset_index(drop=True)
        flows["h_geocode"] = joined["h_geocode"].to_numpy()[: len(flows)]
        flows["w_geocode"] = joined["w_geocode"].to_numpy()[: len(flows)]
        # compute_flow_vectors may drop self-loops, so re-align to surviving
        # rows. The simpler path: re-derive midpoints and filter in parallel.
        flows = _with_geocodes(joined, flows)

        mids_lat = flows["mid_lat"].to_numpy()
        mids_lon = flows["mid_lon"].to_numpy()
        cells = np.array(
            [
                h3.latlng_to_cell(float(lat), float(lon), resolution)
                for lat, lon in zip(mids_lat, mids_lon)
            ]
        )
        mask = cells == hex_id
        per_state.append(flows.loc[mask].reset_index(drop=True))

    return pd.concat(per_state, ignore_index=True)


def _with_geocodes(joined: pd.DataFrame, flows: pd.DataFrame) -> pd.DataFrame:
    """Re-attach h_geocode / w_geocode to the flows frame.

    compute_flow_vectors drops rows where the home and work blocks coincide
    (norm == 0). We recreate the same mask here so columns line up. """
    mid_lat = 0.5 * (joined["h_lat"].to_numpy() + joined["w_lat"].to_numpy())
    mid_lon = 0.5 * (joined["h_lon"].to_numpy() + joined["w_lon"].to_numpy())
    dx = (joined["w_lon"].to_numpy() - joined["h_lon"].to_numpy()) * np.cos(
        np.radians(mid_lat)
    )
    dy = joined["w_lat"].to_numpy() - joined["h_lat"].to_numpy()
    keep = np.hypot(dx, dy) > 0
    return flows.assign(
        h_geocode=joined["h_geocode"].to_numpy()[keep],
        w_geocode=joined["w_geocode"].to_numpy()[keep],
    )


def summarize(flows: pd.DataFrame, top: int) -> None:
    if flows.empty:
        print("No flows land in that hex — double-check the hex id and region.")
        return

    total_workers = int(flows["workers"].sum())
    sum_ux = float((flows["workers"] * flows["ux"]).sum())
    sum_uy = float((flows["workers"] * flows["uy"]).sum())
    magnitude = float(np.hypot(sum_ux, sum_uy))
    coherence = magnitude / total_workers if total_workers else 0.0
    direction_deg = float(np.degrees(np.arctan2(sum_uy, sum_ux)))

    print(f"\nHex summary: {len(flows):,} OD pairs, {total_workers:,} workers")
    print(
        f"  bearing={direction_deg:+.1f}°  magnitude={magnitude:.1f}  "
        f"coherence={coherence:.2f}"
    )

    flows = flows.assign(
        orig=flows["h_geocode"].str[:5].map(county_name),
        dest=flows["w_geocode"].str[:5].map(county_name),
    )
    grouped = (
        flows.groupby(["orig", "dest"], as_index=False)["workers"]
        .sum()
        .sort_values("workers", ascending=False)
    )

    print(f"\nTop {top} origin → destination county pairs in this hex:")
    print(f"  {'orig':<15} → {'dest':<15} {'workers':>10}  {'% of hex':>9}")
    print("  " + "-" * 56)
    for row in grouped.head(top).itertuples(index=False):
        pct = 100 * row.workers / total_workers
        print(
            f"  {row.orig:<15} → {row.dest:<15} {row.workers:>10,}  {pct:>8.1f}%"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument("--hex", required=True, help="H3 cell id")
    parser.add_argument("--year", type=int, default=2022)
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args(argv)

    region = get_region(args.region)
    flows = compute_hex_flows(region, args.year, args.hex)
    summarize(flows, args.top)
    return 0


if __name__ == "__main__":
    sys.exit(main())
