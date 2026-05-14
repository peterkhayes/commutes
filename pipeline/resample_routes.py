"""Resample OSRM polylines into (sample, tangent) rows for hex binning.

The output DataFrame has the same shape as
`build_hex_field.compute_flow_vectors` — mid_lat, mid_lon, ux, uy, workers —
so it drops straight into `assign_hex_columns` + `partial_sums_at` without
touching the aggregation / binary-format layers.

Coordinates use an equirectangular frame: +x = east, +y = north, with a
cos(lat) scaling applied to longitude so tangents are true compass directions.
At metro scale the approximation is accurate to <1% — well under the H3
res-8 cell size (~1.2 km).
"""

from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

# Meters per degree of latitude (mean-earth; accurate to ~0.1% anywhere).
METERS_PER_DEG_LAT = 111_132.954

# Resample spacing along each polyline. Smaller = smoother arrow distribution
# but more rows fed into hex aggregation. 100 m is well below the H3 res-8
# cell size so every cell along a route gets a proportional share of workers.
STEP_M = 100.0


def _segment_lengths_m(polyline: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (seg_len_m, dx_m, dy_m) for consecutive polyline vertices.

    polyline is (N, 2) with columns (lat, lon). Output arrays are (N-1,).
    """
    lat1, lat2 = polyline[:-1, 0], polyline[1:, 0]
    lon1, lon2 = polyline[:-1, 1], polyline[1:, 1]
    cos_lat = np.cos(np.radians(0.5 * (lat1 + lat2)))
    dy_m = (lat2 - lat1) * METERS_PER_DEG_LAT
    dx_m = (lon2 - lon1) * METERS_PER_DEG_LAT * cos_lat
    return np.hypot(dx_m, dy_m), dx_m, dy_m


def resample_polyline(
    polyline: Iterable[Iterable[float]], step_m: float = STEP_M
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Resample a polyline at fixed arc-length spacing.

    Returns arrays (sample_lat, sample_lon, ux, uy). Samples are placed at
    s = step/2, 3·step/2, ... along the route (bin centers) so each sample
    represents an equal-length chunk. Tangents point in the direction of
    the segment containing the sample.

    Short-polyline fallback: when total arc length is < step_m, emits a
    single sample at the midpoint between the first and last vertex, with
    tangent = endpoint direction. This matches the pre-routing midpoint
    binning exactly, so `compute_flow_vectors` is a special case.

    Zero-length / coincident endpoints yield empty arrays.
    """
    # Build row-by-row: pyarrow round-trips `list<list<double>>` as a numpy
    # object array of 1-D arrays, which `np.asarray(polyline, dtype=float64)`
    # can't flatten into (N, 2). Explicit per-row coercion dodges that.
    poly = np.array([[float(p[0]), float(p[1])] for p in polyline], dtype=np.float64)
    if poly.ndim != 2 or poly.shape[0] < 2 or poly.shape[1] != 2:
        raise ValueError(f"polyline must be (N>=2, 2), got shape {poly.shape}")

    seg_len, dx_m, dy_m = _segment_lengths_m(poly)
    total = float(seg_len.sum())

    if total < step_m:
        mid_lat = 0.5 * (poly[0, 0] + poly[-1, 0])
        mid_lon = 0.5 * (poly[0, 1] + poly[-1, 1])
        cos_lat = np.cos(np.radians(mid_lat))
        dx = (poly[-1, 1] - poly[0, 1]) * cos_lat
        dy = poly[-1, 0] - poly[0, 0]
        norm = float(np.hypot(dx, dy))
        empty = np.empty(0, dtype=np.float64)
        if norm == 0.0:
            return empty, empty, empty, empty
        return (
            np.array([mid_lat]),
            np.array([mid_lon]),
            np.array([dx / norm]),
            np.array([dy / norm]),
        )

    cum = np.concatenate(([0.0], np.cumsum(seg_len)))
    s = np.arange(0.5 * step_m, total, step_m)
    # Segment index for each sample — cum[idx] <= s < cum[idx+1].
    idx = np.clip(np.searchsorted(cum, s, side="right") - 1, 0, len(seg_len) - 1)
    t = (s - cum[idx]) / np.maximum(seg_len[idx], 1e-9)

    sample_lat = poly[idx, 0] + t * (poly[idx + 1, 0] - poly[idx, 0])
    sample_lon = poly[idx, 1] + t * (poly[idx + 1, 1] - poly[idx, 1])

    tangent_norm = np.maximum(np.hypot(dx_m[idx], dy_m[idx]), 1e-9)
    ux = dx_m[idx] / tangent_norm
    uy = dy_m[idx] / tangent_norm
    return sample_lat, sample_lon, ux, uy


def expand_routes(routes: pd.DataFrame, step_m: float = STEP_M) -> pd.DataFrame:
    """Expand one row per tract-pair into N rows, one per resampled sample.

    Input columns: `polyline` (list of [lat, lon] pairs) and `workers` (float).
    Output columns: mid_lat, mid_lon, ux, uy, workers — matching the shape
    produced by `build_hex_field.compute_flow_vectors`. Per-sample workers =
    workers / n_samples so total worker mass is conserved.
    """
    lat_parts: list[np.ndarray] = []
    lon_parts: list[np.ndarray] = []
    ux_parts: list[np.ndarray] = []
    uy_parts: list[np.ndarray] = []
    w_parts: list[np.ndarray] = []

    for polyline, workers in zip(routes["polyline"], routes["workers"]):
        lats, lons, ux, uy = resample_polyline(polyline, step_m)
        n = len(lats)
        if n == 0:
            continue
        lat_parts.append(lats)
        lon_parts.append(lons)
        ux_parts.append(ux)
        uy_parts.append(uy)
        w_parts.append(np.full(n, float(workers) / n, dtype=np.float64))

    if not lat_parts:
        return pd.DataFrame(
            {c: np.empty(0) for c in ("mid_lat", "mid_lon", "ux", "uy", "workers")}
        )

    return pd.DataFrame(
        {
            "mid_lat": np.concatenate(lat_parts),
            "mid_lon": np.concatenate(lon_parts),
            "ux": np.concatenate(ux_parts),
            "uy": np.concatenate(uy_parts),
            "workers": np.concatenate(w_parts),
        }
    )
