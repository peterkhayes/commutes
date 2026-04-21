import type { Hex, HexField } from "./types";

/** Packed binary format produced by pipeline/build_hex_field.py
 *  (write_hex_field_binary). Little-endian throughout.
 *
 *  Header (16 bytes):
 *    0:  magic "CDHF"       4 bytes
 *    4:  version u32        = 1
 *    8:  hex_count u32
 *    12: h3_resolution u32
 *
 *  Body (hex_count × 20 bytes):
 *    0:  h3_id u64  (h3-js cell id as 15-char lowercase hex)
 *    8:  direction f32  (degrees, math convention)
 *    12: magnitude f32
 *    16: coherence f32
 */
const MAGIC = "CDHF";
const VERSION = 1;
const HEADER_SIZE = 16;
const RECORD_SIZE = 20;

export function parseHexField(buffer: ArrayBuffer): HexField {
  if (buffer.byteLength < HEADER_SIZE) {
    throw new Error(
      `hex field: truncated header (${buffer.byteLength} bytes)`,
    );
  }
  const dv = new DataView(buffer);

  const magic = String.fromCharCode(
    dv.getUint8(0),
    dv.getUint8(1),
    dv.getUint8(2),
    dv.getUint8(3),
  );
  if (magic !== MAGIC) {
    throw new Error(`hex field: bad magic ${JSON.stringify(magic)}`);
  }
  const version = dv.getUint32(4, true);
  if (version !== VERSION) {
    throw new Error(`hex field: unsupported version ${version}`);
  }
  const hexCount = dv.getUint32(8, true);
  const h3Resolution = dv.getUint32(12, true);

  const expected = HEADER_SIZE + hexCount * RECORD_SIZE;
  if (buffer.byteLength !== expected) {
    throw new Error(
      `hex field: size mismatch (got ${buffer.byteLength}, expected ${expected})`,
    );
  }

  const hexes: Hex[] = new Array(hexCount);
  let off = HEADER_SIZE;
  for (let i = 0; i < hexCount; i++) {
    const h = dv.getBigUint64(off, true).toString(16);
    const dir = dv.getFloat32(off + 8, true);
    const mag = dv.getFloat32(off + 12, true);
    const coh = dv.getFloat32(off + 16, true);
    hexes[i] = { h, dir, mag, coh };
    off += RECORD_SIZE;
  }

  return { h3Resolution, hexes };
}
