"""Shared cache directory paths, overridable via env vars.

- PIPELINE_CACHE_DIR: LODES + TIGER downloads, route Parquet, etc.
  Defaults to pipeline/cache/.
- OSM_DATA_DIR: OSM PBFs and OSRM preprocessed artifacts (can be huge).
  Defaults to $PIPELINE_CACHE_DIR/osm.

Both can point at an external drive if local disk is tight.
"""

from __future__ import annotations

import os
from pathlib import Path


def _resolve(env_var: str, default: Path) -> Path:
    raw = os.environ.get(env_var)
    return Path(raw).expanduser() if raw else default


CACHE_DIR: Path = _resolve(
    "PIPELINE_CACHE_DIR", Path(__file__).parent / "cache"
)
OSM_DATA_DIR: Path = _resolve("OSM_DATA_DIR", CACHE_DIR / "osm")
