import type { Hex } from "./types";

export type ColorMode = "direction" | "volume" | "coherence";

export type RGB = [number, number, number];

const MIN_ALPHA = 70;
const MAX_ALPHA = 240;

/** Applied to every non-`flat` mode so low-coherence noise fades out and
 *  dominant flows pop. Alpha = lerp(min, max, coh^1.4). */
function alphaFromCoherence(coh: number): number {
  const t = Math.pow(Math.min(1, Math.max(0, coh)), 1.4);
  return Math.round(MIN_ALPHA + (MAX_ALPHA - MIN_ALPHA) * t);
}

/** Cyclic hue from a bearing in degrees (math convention). 0° (east) → red,
 *  90° (north) → green, 180° (west) → cyan, 270° (south) → magenta. */
function hueForDirection(dirDeg: number): RGB {
  const h = ((dirDeg % 360) + 360) % 360;
  // Lightness 0.5 keeps all hues visible on a light basemap; saturation high
  // so colors are distinct even through the dark outline.
  return hslToRgb(h, 0.9, 0.5);
}

function hslToRgb(h: number, s: number, l: number): RGB {
  const c = (1 - Math.abs(2 * l - 1)) * s;
  const hh = h / 60;
  const x = c * (1 - Math.abs((hh % 2) - 1));
  let r = 0;
  let g = 0;
  let b = 0;
  if (hh < 1) {
    r = c;
    g = x;
  } else if (hh < 2) {
    r = x;
    g = c;
  } else if (hh < 3) {
    g = c;
    b = x;
  } else if (hh < 4) {
    g = x;
    b = c;
  } else if (hh < 5) {
    r = x;
    b = c;
  } else {
    r = c;
    b = x;
  }
  const m = l - c / 2;
  return [
    Math.round((r + m) * 255),
    Math.round((g + m) * 255),
    Math.round((b + m) * 255),
  ];
}

/** Sequential ramp tuned for a light basemap: pale blue → blue → purple → red.
 *  Going through purple instead of straight teal-to-red dodges the muddy
 *  brown midpoint that direct RGB interpolation produces between teal
 *  (35,140,175) and red (180,40,50). Dark = high value. */
const SEQUENTIAL_STOPS: readonly RGB[] = [
  [195, 215, 230],   // pale cool blue (low)
  [80, 130, 200],    // strong blue
  [140, 70, 175],    // purple
  [205, 55, 75],     // bright red
  [135, 25, 35],     // deep red (high)
];

function sequential(t: number): RGB {
  const x = Math.min(1, Math.max(0, t));
  const n = SEQUENTIAL_STOPS.length - 1;
  const scaled = x * n;
  const i = Math.min(n - 1, Math.floor(scaled));
  const frac = scaled - i;
  const a = SEQUENTIAL_STOPS[i]!;
  const b = SEQUENTIAL_STOPS[i + 1]!;
  return [
    Math.round(a[0] + (b[0] - a[0]) * frac),
    Math.round(a[1] + (b[1] - a[1]) * frac),
    Math.round(a[2] + (b[2] - a[2]) * frac),
  ];
}

export interface ColorContext {
  mode: ColorMode;
  /** Reference magnitude used to normalize the magnitude ramp (p95-ish). */
  magnitudeScale: number;
  /** Added to the hex's bearing before hue lookup. Use 180 in "evening" mode
   *  so the color matches the arrow's on-screen direction after flipping. */
  directionOffset: number;
}

/** Compute the RGBA tint for one hex given the current color mode. */
export function colorFor(hex: Hex, ctx: ColorContext): [number, number, number, number] {
  const alpha = alphaFromCoherence(hex.coh);
  switch (ctx.mode) {
    case "direction": {
      const [r, g, b] = hueForDirection(hex.dir + ctx.directionOffset);
      return [r, g, b, alpha];
    }
    case "volume": {
      const t = Math.log1p(hex.mag) / Math.log1p(ctx.magnitudeScale);
      const [r, g, b] = sequential(t);
      return [r, g, b, alpha];
    }
    case "coherence": {
      // Real corridors top out around coh ≈ 0.6 (Bay Bridge: 0.55), so a
      // linear lookup leaves the most informative cells stranded in the cool
      // blue half of the ramp. Sqrt-warp pushes mid-coherence into the red
      // end: 0.55 → 0.74, 0.30 → 0.55.
      const [r, g, b] = sequential(Math.sqrt(hex.coh));
      return [r, g, b, alpha];
    }
  }
}
