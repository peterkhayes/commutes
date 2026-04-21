import { IconLayer } from "@deck.gl/layers";
import { cellToLatLng } from "h3-js";

import { createArrowCanvas } from "./arrow";
import { colorFor, type ColorMode } from "./colormap";
import type { Hex, TimeOfDay } from "./types";

const ICON_SIZE_PX = 128;
const MIN_ARROW_PX = 8;
const MAX_ARROW_PX = 58;
/** Higher = more dynamic range emphasized on high-flow hexes. 1.0 is linear,
 *  values >1 compress the low end so the tail of tiny flows recedes. */
const SIZE_GAMMA = 1.35;

const ARROW_ATLAS_URL = createArrowCanvas(ICON_SIZE_PX).toDataURL("image/png");
const ICON_MAPPING = {
  arrow: {
    x: 0,
    y: 0,
    width: ICON_SIZE_PX,
    height: ICON_SIZE_PX,
    anchorX: ICON_SIZE_PX / 2,
    anchorY: ICON_SIZE_PX / 2,
    mask: true,
  },
} as const;

interface VectorFieldLayerOptions {
  hexes: readonly Hex[];
  time: TimeOfDay;
  colorMode: ColorMode;
  /** Scale reference used to normalize arrow lengths and the magnitude ramp —
   *  typically a high percentile of magnitudes across the dataset. */
  magnitudeScale: number;
  /** Multiplier applied to every arrow's pixel size. Driven by map zoom so
   *  arrows shrink when zoomed out. 1.0 = full size. */
  sizeScale: number;
  onHover: (hex: Hex | null, pixel: [number, number] | null) => void;
}

/** Build a deck.gl IconLayer that renders the per-hex vector field. */
export function vectorFieldLayer({
  hexes,
  time,
  colorMode,
  magnitudeScale,
  sizeScale,
  onHover,
}: VectorFieldLayerOptions): IconLayer<Hex> {
  const angleOffset = time === "evening" ? 180 : 0;
  const logScale = Math.log1p(magnitudeScale);

  return new IconLayer<Hex>({
    id: "vector-field",
    data: hexes as Hex[],
    iconAtlas: ARROW_ATLAS_URL,
    iconMapping: ICON_MAPPING,
    getIcon: () => "arrow",
    sizeUnits: "pixels",
    sizeScale,
    getPosition: (h) => {
      const [lat, lng] = cellToLatLng(h.h);
      return [lng, lat];
    },
    getAngle: (h) => h.dir + angleOffset,
    getSize: (h) => {
      const norm = Math.min(1, Math.log1p(h.mag) / logScale);
      const t = Math.pow(norm, SIZE_GAMMA);
      return MIN_ARROW_PX + (MAX_ARROW_PX - MIN_ARROW_PX) * t;
    },
    getColor: (h) =>
      colorFor(h, {
        mode: colorMode,
        magnitudeScale,
        directionOffset: angleOffset,
      }),
    pickable: true,
    onHover: (info) => {
      if (info.object && info.x != null && info.y != null) {
        onHover(info.object as Hex, [info.x, info.y]);
      } else {
        onHover(null, null);
      }
    },
    updateTriggers: {
      getAngle: [time],
      getColor: [colorMode, time],
    },
  });
}

/** A reasonable scale reference for arrow length — the 95th-percentile
 *  magnitude. Clamps outliers from dominating the visual scale. */
export function magnitudeScale(hexes: readonly Hex[]): number {
  if (hexes.length === 0) return 1;
  const sorted = hexes.map((h) => h.mag).sort((a, b) => a - b);
  const idx = Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95));
  return sorted[idx] ?? 1;
}

/** Shrink arrows when zoomed out so the field stays legible.
 *
 * - At zoom ≥ FULL_ZOOM (~neighborhood) arrows render at full pixel size.
 * - Below that they shrink linearly to a floor at MIN_ZOOM (region view).
 * - Below MIN_ZOOM they stay at MIN_SCALE so they don't vanish entirely. */
const FULL_ZOOM = 12;
const MIN_ZOOM = 7;
const MIN_SCALE = 0.35;

export function sizeScaleForZoom(zoom: number): number {
  if (zoom >= FULL_ZOOM) return 1;
  if (zoom <= MIN_ZOOM) return MIN_SCALE;
  const t = (zoom - MIN_ZOOM) / (FULL_ZOOM - MIN_ZOOM);
  return MIN_SCALE + (1 - MIN_SCALE) * t;
}
