#!/usr/bin/env python3
"""Round-trip test for the packed-binary hex field format.

Writes a synthetic 3-hex field with `write_hex_field_binary`, re-parses the
bytes, and asserts header + records match. Keeps the Python writer honest
against the format spec that `web/src/hexField.ts` mirrors.
"""

from __future__ import annotations

import struct
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from build_hex_field import (  # noqa: E402
    HEX_FIELD_HEADER,
    HEX_FIELD_MAGIC,
    HEX_FIELD_RECORD_DTYPE,
    HEX_FIELD_VERSION,
    write_hex_field_binary,
)


def test_roundtrip() -> None:
    hexes = pd.DataFrame(
        {
            # Three arbitrary but valid h3 res-8 cell IDs, as 15-char hex strings.
            "hex_id": ["882830828dfffff", "882830829bfffff", "88283082a5fffff"],
            "direction": [0.0, 123.456, -179.9],
            "magnitude": [1.0, 12345.75, 0.125],
            "coherence": [0.0, 0.5, 1.0],
        }
    )

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hex-field.bin"
        write_hex_field_binary(hexes, h3_resolution=8, out_path=out)
        blob = out.read_bytes()

    magic, version, count, resolution = HEX_FIELD_HEADER.unpack_from(blob, 0)
    assert magic == HEX_FIELD_MAGIC, magic
    assert version == HEX_FIELD_VERSION, version
    assert count == 3, count
    assert resolution == 8, resolution

    body = np.frombuffer(
        blob, dtype=HEX_FIELD_RECORD_DTYPE, count=count, offset=HEX_FIELD_HEADER.size
    )
    expected_ids = np.array([int(h, 16) for h in hexes["hex_id"]], dtype="<u8")
    assert np.array_equal(body["h3_id"], expected_ids)

    # f32 round-trip — use float32 tolerance, not the generic np.allclose default.
    np.testing.assert_allclose(body["dir"], hexes["direction"].to_numpy(), rtol=1e-5, atol=1e-4)
    np.testing.assert_allclose(body["mag"], hexes["magnitude"].to_numpy(), rtol=1e-5, atol=1e-4)
    np.testing.assert_allclose(body["coh"], hexes["coherence"].to_numpy(), rtol=1e-5, atol=1e-4)


def test_total_size_matches_spec() -> None:
    hexes = pd.DataFrame(
        {
            "hex_id": ["882830828dfffff"],
            "direction": [42.0],
            "magnitude": [1.0],
            "coherence": [0.9],
        }
    )
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hex-field.bin"
        write_hex_field_binary(hexes, h3_resolution=8, out_path=out)
        size = out.stat().st_size
    # 16 byte header + 20 bytes per record.
    assert size == 16 + 20, size
    assert HEX_FIELD_HEADER.size == 16
    assert HEX_FIELD_RECORD_DTYPE.itemsize == 20


def main() -> int:
    test_roundtrip()
    test_total_size_matches_spec()
    print("OK — hex field binary round-trip passes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
