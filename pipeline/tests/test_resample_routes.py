#!/usr/bin/env python3
"""Unit tests for polyline resampling + tangent computation.

Three cases cover the core behaviors:
  - Straight east-west line: all tangents point east, sample count tracks length/step.
  - Right-angle corner: tangents reflect which segment each sample sits on.
  - Short polyline: falls back to a single midpoint sample whose tangent matches
    what `compute_flow_vectors` produces for the same endpoints.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from build_hex_field import compute_flow_vectors  # noqa: E402
from resample_routes import (  # noqa: E402
    METERS_PER_DEG_LAT,
    STEP_M,
    expand_routes,
    resample_polyline,
)


def _deg_lon_per_m(lat_deg: float) -> float:
    return 1.0 / (METERS_PER_DEG_LAT * np.cos(np.radians(lat_deg)))


def test_straight_east_west() -> None:
    # 1 km line at lat 37.77, stepping 100 m east. Expect ~10 samples pointing east.
    lat = 37.77
    dlon = 1000.0 * _deg_lon_per_m(lat)
    polyline = [[lat, -122.42], [lat, -122.42 + dlon]]

    lats, lons, ux, uy = resample_polyline(polyline, step_m=STEP_M)

    assert len(lats) == 10, len(lats)
    np.testing.assert_allclose(lats, lat, atol=1e-9)
    # Tangent pointing east: ux ≈ +1, uy ≈ 0.
    np.testing.assert_allclose(ux, 1.0, atol=1e-6)
    np.testing.assert_allclose(uy, 0.0, atol=1e-6)
    # Sample longitudes should be strictly monotone.
    assert np.all(np.diff(lons) > 0)


def test_right_angle_corner() -> None:
    # 500 m east, then 500 m north. 10 samples total at 100 m step — first 5
    # should point east, last 5 should point north.
    lat0 = 37.77
    lon0 = -122.42
    dlon = 500.0 * _deg_lon_per_m(lat0)
    dlat = 500.0 / METERS_PER_DEG_LAT
    polyline = [
        [lat0, lon0],
        [lat0, lon0 + dlon],
        [lat0 + dlat, lon0 + dlon],
    ]

    lats, lons, ux, uy = resample_polyline(polyline, step_m=STEP_M)

    assert len(lats) == 10, len(lats)
    # First leg tangents: east.
    np.testing.assert_allclose(ux[:5], 1.0, atol=1e-4)
    np.testing.assert_allclose(uy[:5], 0.0, atol=1e-4)
    # Second leg tangents: north.
    np.testing.assert_allclose(ux[5:], 0.0, atol=1e-4)
    np.testing.assert_allclose(uy[5:], 1.0, atol=1e-4)


def test_short_polyline_matches_midpoint_binning() -> None:
    # Two endpoints 50 m apart — below STEP_M, so the fallback fires. The
    # resulting (mid, tangent) must match `compute_flow_vectors` for the same
    # OD pair so the pre-routing midpoint mode is a special case of route mode.
    lat0, lon0 = 37.77, -122.42
    dlon = 50.0 * _deg_lon_per_m(lat0)
    polyline = [[lat0, lon0], [lat0, lon0 + dlon]]

    lats, lons, ux, uy = resample_polyline(polyline, step_m=STEP_M)
    assert len(lats) == 1

    # Same pair through the midpoint path.
    od = pd.DataFrame(
        {
            "h_lat": [lat0],
            "h_lon": [lon0],
            "w_lat": [lat0],
            "w_lon": [lon0 + dlon],
            "S000": [1],
        }
    )
    midpoint = compute_flow_vectors(od)
    np.testing.assert_allclose(lats[0], midpoint["mid_lat"].iloc[0])
    np.testing.assert_allclose(lons[0], midpoint["mid_lon"].iloc[0])
    np.testing.assert_allclose(ux[0], midpoint["ux"].iloc[0], atol=1e-6)
    np.testing.assert_allclose(uy[0], midpoint["uy"].iloc[0], atol=1e-6)


def test_expand_routes_conserves_workers() -> None:
    # Two routes, 1 km and 500 m. expand_routes should split each route's
    # workers uniformly across its samples; totals must match input.
    lat = 37.77
    dlon_1km = 1000.0 * _deg_lon_per_m(lat)
    dlon_500m = 500.0 * _deg_lon_per_m(lat)
    routes = pd.DataFrame(
        {
            "polyline": [
                [[lat, -122.42], [lat, -122.42 + dlon_1km]],
                [[lat, -122.40], [lat, -122.40 + dlon_500m]],
            ],
            "workers": [100.0, 50.0],
        }
    )

    out = expand_routes(routes, step_m=STEP_M)

    # 10 + 5 samples.
    assert len(out) == 15, len(out)
    # Worker mass conserved.
    np.testing.assert_allclose(out["workers"].sum(), 150.0)
    # All tangents still pointing east.
    np.testing.assert_allclose(out["ux"].to_numpy(), 1.0, atol=1e-6)


def main() -> int:
    test_straight_east_west()
    test_right_angle_corner()
    test_short_polyline_matches_midpoint_binning()
    test_expand_routes_conserves_workers()
    print("OK — resample_routes passes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
