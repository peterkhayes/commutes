import { describe, expect, it } from "vitest";

import { parseHexField } from "./hexField";

function build(
  magic: string,
  version: number,
  records: Array<{ id: bigint; dir: number; mag: number; coh: number }>,
  resolution = 8,
): ArrayBuffer {
  const buf = new ArrayBuffer(16 + records.length * 20);
  const dv = new DataView(buf);
  for (let i = 0; i < 4; i++) dv.setUint8(i, magic.charCodeAt(i));
  dv.setUint32(4, version, true);
  dv.setUint32(8, records.length, true);
  dv.setUint32(12, resolution, true);
  let off = 16;
  for (const r of records) {
    dv.setBigUint64(off, r.id, true);
    dv.setFloat32(off + 8, r.dir, true);
    dv.setFloat32(off + 12, r.mag, true);
    dv.setFloat32(off + 16, r.coh, true);
    off += 20;
  }
  return buf;
}

describe("parseHexField", () => {
  it("round-trips two records", () => {
    const records = [
      {
        id: BigInt("0x882830828dfffff"),
        dir: 123.456,
        mag: 12345.75,
        coh: 0.5,
      },
      { id: BigInt("0x882830829bfffff"), dir: -179.9, mag: 0.125, coh: 1.0 },
    ];
    const field = parseHexField(build("CDHF", 1, records));

    expect(field.h3Resolution).toBe(8);
    expect(field.hexes).toHaveLength(2);
    expect(field.hexes[0]!.h).toBe("882830828dfffff");
    expect(field.hexes[0]!.dir).toBeCloseTo(123.456, 3);
    expect(field.hexes[0]!.mag).toBeCloseTo(12345.75, 2);
    expect(field.hexes[0]!.coh).toBeCloseTo(0.5, 5);
    expect(field.hexes[1]!.h).toBe("882830829bfffff");
    expect(field.hexes[1]!.dir).toBeCloseTo(-179.9, 3);
  });

  it("rejects a bad magic", () => {
    expect(() => parseHexField(build("XXXX", 1, []))).toThrow(/bad magic/);
  });

  it("rejects an unsupported version", () => {
    expect(() => parseHexField(build("CDHF", 2, []))).toThrow(
      /unsupported version/,
    );
  });

  it("rejects a truncated payload", () => {
    const good = build("CDHF", 1, [
      { id: 1n, dir: 0, mag: 0, coh: 0 },
      { id: 2n, dir: 0, mag: 0, coh: 0 },
    ]);
    // Claim 2 records in the header but only ship one in the body.
    const truncated = good.slice(0, 16 + 20);
    expect(() => parseHexField(truncated)).toThrow(/size mismatch/);
  });
});
