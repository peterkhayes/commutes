#!/usr/bin/env python3
"""Download LODES OD CSVs and TIGER block shapefiles for a region.

Idempotent: files already present in cache/ are skipped. Files land in
pipeline/cache/ which is gitignored — the cached blobs total hundreds of MB.

Usage:
    ./download_lodes.py --region sf-bay [--year 2022]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import requests
from tqdm import tqdm

from regions import get_region, state_fips

CACHE_DIR = Path(__file__).parent / "cache"
DEFAULT_YEAR = 2022

LODES_OD_URL = (
    "https://lehd.ces.census.gov/data/lodes/LODES8/{state}/od/"
    "{state}_od_main_JT00_{year}.csv.gz"
)
TIGER_BLOCK_URL = (
    "https://www2.census.gov/geo/tiger/TIGER{year}/TABBLOCK20/"
    "tl_{year}_{fips}_tabblock20.zip"
)


def stream_download(url: str, dest: Path) -> None:
    """Download url → dest with a progress bar. Skip if dest already exists."""
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  cached: {dest.name}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        with tmp.open("wb") as f, tqdm(
            total=total, unit="B", unit_scale=True, desc=dest.name
        ) as bar:
            for chunk in r.iter_content(chunk_size=1 << 16):
                if chunk:
                    f.write(chunk)
                    bar.update(len(chunk))
    tmp.rename(dest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR)
    args = parser.parse_args(argv)

    region = get_region(args.region)

    for state in region.states:
        print(f"[{state}] LODES OD CSV")
        stream_download(
            LODES_OD_URL.format(state=state, year=args.year),
            CACHE_DIR / f"{state}_od_main_JT00_{args.year}.csv.gz",
        )

        fips = state_fips(state)
        print(f"[{state}] TIGER block shapefile")
        stream_download(
            TIGER_BLOCK_URL.format(year=args.year, fips=fips),
            CACHE_DIR / f"tl_{args.year}_{fips}_tabblock20.zip",
        )

    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
