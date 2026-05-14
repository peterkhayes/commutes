"""Region definitions.

Adding a metro is just a new entry here — no other code changes required. The
pipeline scripts read REGIONS by name via --region.

county_fips entries are full 5-digit state+county FIPS codes (e.g. "06075" for
San Francisco). OD rows are kept only when both home and work blocks fall in
one of the listed counties. LODES census block GEOIDs are 15 digits and begin
with the 5-digit county FIPS, so filtering is a prefix check.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Region:
    # Lowercase USPS 2-letter state codes for LODES OD downloads.
    states: tuple[str, ...]
    # (west, south, east, north) in degrees; used as the frontend's initial view.
    bbox: tuple[float, float, float, float]
    # H3 resolutions to bin at, one per LOD. Listed finest-first; the frontend
    # picks among them based on zoom. r5 ≈ 250 km², r6 ≈ 36 km², r7 ≈ 5 km²,
    # r8 ≈ 0.7 km². The finest entry is what's shown when fully zoomed in.
    h3_resolutions: tuple[int, ...]
    # 5-digit state+county FIPS codes defining the metro footprint.
    county_fips: tuple[str, ...]
    # Human-readable label shown in the region dropdown.
    label: str
    # Geofabrik regional OSM extract slug (e.g. "us-west"). Used by the road
    # routing pipeline to fetch the parent PBF before clipping to the region's
    # county polygons. None for regions that don't need routing.
    osm_source: str | None = None


REGIONS: dict[str, Region] = {
    # Dev-tier: a single county (San Francisco). ~30 sec routing, ~80 MB OSRM —
    # the fast loop for exercising the routing plumbing. No bridges.
    "sf-only": Region(
        states=("ca",),
        bbox=(-122.52, 37.70, -122.35, 37.83),
        h3_resolutions=(8, 7, 6, 5),
        county_fips=("06075",),  # San Francisco
        label="San Francisco (city)",
        osm_source="california",
    ),
    # Dev-tier: SF + Alameda, enough to validate Bay Bridge arrows and the
    # disappearance of offshore-midpoint artifacts.
    "sf-east-bay": Region(
        states=("ca",),
        bbox=(-122.52, 37.45, -121.85, 37.91),
        h3_resolutions=(8, 7, 6, 5),
        county_fips=(
            "06001",  # Alameda
            "06075",  # San Francisco
        ),
        label="SF + East Bay",
        osm_source="california",
    ),
    "sf-bay": Region(
        states=("ca",),
        bbox=(-123.02, 36.89, -121.21, 38.86),
        h3_resolutions=(8, 7, 6, 5),
        county_fips=(
            "06001",  # Alameda
            "06013",  # Contra Costa
            "06041",  # Marin
            "06055",  # Napa
            "06075",  # San Francisco
            "06081",  # San Mateo
            "06085",  # Santa Clara
            "06095",  # Solano
            "06097",  # Sonoma
        ),
        label="San Francisco Bay Area",
        osm_source="california",
    ),
    # LA–Long Beach–Anaheim CSA. The 5 counties span 200 mi east-west, but the
    # bbox is clipped well west of the Joshua Tree / Mojave parts of Riverside
    # and San Bernardino — those reach to the AZ border and are empty desert
    # for commuting purposes. The eastern cutoff covers Palm Desert; anything
    # further out has no meaningful LODES flow.
    "la-csa": Region(
        states=("ca",),
        bbox=(-119.6, 33.4, -116.5, 35.2),
        h3_resolutions=(8, 7, 6, 5),
        county_fips=(
            "06037",  # Los Angeles
            "06059",  # Orange
            "06065",  # Riverside
            "06071",  # San Bernardino
            "06111",  # Ventura
        ),
        label="Los Angeles CSA",
        osm_source="california",
    ),
}


# USPS 2-letter → 2-digit state FIPS. Only the states currently referenced by
# any region need to be listed; extend as new regions are added.
STATE_FIPS: dict[str, str] = {
    "ca": "06",
}


def state_fips(state: str) -> str:
    try:
        return STATE_FIPS[state]
    except KeyError as e:
        raise KeyError(
            f"State {state!r} not in STATE_FIPS. Add it to pipeline/regions.py."
        ) from e


def get_region(name: str) -> Region:
    try:
        return REGIONS[name]
    except KeyError as e:
        available = ", ".join(sorted(REGIONS))
        raise SystemExit(f"Unknown region {name!r}. Available: {available}") from e
