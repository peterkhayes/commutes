#!/usr/bin/env python3
"""Prepare an OSM PBF clipped to a region's bbox, ready for OSRM.

Steps (all idempotent — existing outputs are skipped):
  1. Download the Geofabrik parent extract (e.g. california-latest.osm.pbf).
  2. Shell out to `osmium extract` to clip the parent PBF to the region's bbox.

Output: $OSM_DATA_DIR/{region}.osm.pbf

The Geofabrik PBF is shared across metros that reference the same osm_source
(e.g. all California regions share california-latest.osm.pbf), so downloading
it once pays off across multiple metros.

bbox is taken from `Region.bbox` — tight enough around each metro to keep
OSRM preprocessed size manageable, loose enough to include freeway on-ramps
outside the strict county boundary.

Usage:
    ./osm_prepare.py --region sf-bay
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from download_lodes import stream_download  # noqa: E402
from paths import OSM_DATA_DIR  # noqa: E402
from regions import get_region  # noqa: E402

# Geofabrik layout: regional extracts (us-west, us-northeast, …) live directly
# under north-america/; individual states (california, oregon, …) live under
# north-america/us/. The slug determines which bucket — keep the split explicit
# rather than guessing.
GEOFABRIK_US_REGIONS = {"us-west", "us-midwest", "us-south", "us-northeast"}


def _geofabrik_url(slug: str) -> str:
    if slug in GEOFABRIK_US_REGIONS:
        return f"https://download.geofabrik.de/north-america/{slug}-latest.osm.pbf"
    # Individual state — e.g. slug="california".
    return f"https://download.geofabrik.de/north-america/us/{slug}-latest.osm.pbf"


def _assert_pbf(path: Path) -> None:
    """Fail loudly if `path` looks like an HTML error page instead of a PBF.

    Geofabrik returns a 200 HTML page for missing slugs, so stream_download's
    success/existence check isn't enough — a bad `osm_source` would otherwise
    silently cache a ~10 KB HTML file that crashes osmium several steps later
    with an opaque decode error.
    """
    size = path.stat().st_size
    with path.open("rb") as f:
        head = f.read(16)
    if size < 1_000_000 or head.lstrip().startswith(b"<"):
        raise SystemExit(
            f"{path} looks like HTML / is too small to be a PBF "
            f"({size:,} bytes). Delete it and re-run osm-prepare — the "
            f"Geofabrik slug in regions.py is probably wrong."
        )


def _osmium_extract_bbox(
    parent_pbf: Path,
    bbox: tuple[float, float, float, float],
    output_pbf: Path,
) -> None:
    """Call osmium to clip parent_pbf to bbox → output_pbf.

    bbox is (west, south, east, north). complete_ways strategy keeps ways
    whole even if they cross the boundary, which matters for routing
    continuity across the edge.
    """
    west, south, east, north = bbox
    cmd = [
        "osmium", "extract",
        "--bbox", f"{west},{south},{east},{north}",
        "--strategy", "complete_ways",
        "--overwrite",
        "-o", str(output_pbf),
        str(parent_pbf),
    ]
    print("$ " + " ".join(cmd))
    subprocess.run(cmd, check=True)


def run(region_name: str) -> None:
    region = get_region(region_name)
    if region.osm_source is None:
        raise SystemExit(f"Region {region_name!r} has no osm_source set.")

    OSM_DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Parent Geofabrik PBF (shared across regions on the same osm_source).
    parent_pbf = OSM_DATA_DIR / f"{region.osm_source}-latest.osm.pbf"
    stream_download(_geofabrik_url(region.osm_source), parent_pbf)
    _assert_pbf(parent_pbf)

    output_pbf = OSM_DATA_DIR / f"{region_name}.osm.pbf"
    if output_pbf.exists():
        print(f"  cached: {output_pbf.name}")
        return

    # 2. Clip to bbox.
    _osmium_extract_bbox(parent_pbf, region.bbox, output_pbf)
    print(f"Wrote {output_pbf} ({output_pbf.stat().st_size:,} bytes)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    args = parser.parse_args(argv)
    run(args.region)
    return 0


if __name__ == "__main__":
    sys.exit(main())
