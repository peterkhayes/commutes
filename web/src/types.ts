export interface Hex {
  /** H3 cell id (hex string). */
  h: string;
  /** Direction of the worker-weighted mean flow, in degrees, math convention
   *  (0° = east, 90° = north). Encodes home→work. */
  dir: number;
  /** Magnitude of the worker-weighted vector sum. Proxy for flow volume. */
  mag: number;
  /** Coherence in [0, 1] — how unidirectional flows through this cell are. */
  coh: number;
}

export interface HexField {
  h3Resolution: number;
  hexes: Hex[];
}

export interface RegionEntry {
  id: string;
  label: string;
  /** [west, south, east, north] in degrees. */
  bbox: [number, number, number, number];
  /** Path (relative to /data/) of the hex-field binary. */
  data: string;
}

export interface Manifest {
  regions: RegionEntry[];
}

export type TimeOfDay = "morning" | "evening";
