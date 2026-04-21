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
    # H3 resolution for hex binning. 7 ≈ 5 km² cells, 8 ≈ 0.7 km².
    h3_resolution: int
    # 5-digit state+county FIPS codes defining the metro footprint.
    county_fips: tuple[str, ...]
    # Human-readable label shown in the region dropdown.
    label: str


REGIONS: dict[str, Region] = {
    "sf-bay": Region(
        states=("ca",),
        bbox=(-123.02, 36.89, -121.21, 38.86),
        h3_resolution=8,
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
