import type { ColorMode } from "./colormap";

/** Update the swatch + caption under the control panel to match the current
 *  color mode. */
export function updateLegend(mode: ColorMode): void {
  const swatch = document.getElementById("legend-swatch");
  const text = document.getElementById("legend-text");
  if (!swatch || !text) return;

  swatch.style.background = SWATCH_BACKGROUND[mode];
  swatch.className = mode === "direction" ? "swatch swatch-wheel" : "swatch";
  text.innerHTML = LEGEND_TEXT[mode];
}

const SWATCH_BACKGROUND: Record<ColorMode, string> = {
  // Cyclic hue wheel — matches the HSL mapping in colormap.ts.
  direction:
    "conic-gradient(from 90deg, " +
    "hsl(0 85% 60%), hsl(60 85% 60%), hsl(120 85% 60%), " +
    "hsl(180 85% 60%), hsl(240 85% 60%), hsl(300 85% 60%), hsl(360 85% 60%))",
  // Sequential ramp — matches SEQUENTIAL_STOPS in colormap.ts.
  magnitude:
    "linear-gradient(to right, rgb(190,210,225), rgb(35,140,175), rgb(180,40,50))",
  coherence:
    "linear-gradient(to right, rgb(190,210,225), rgb(35,140,175), rgb(180,40,50))",
};

const LEGEND_TEXT: Record<ColorMode, string> = {
  direction:
    "<b>Color = bearing.</b> Red→east, green→north, cyan→west, magenta→south. Length = log-scaled flow volume; opacity = coherence.",
  magnitude:
    "<b>Color = flow volume.</b> Pale→low, red→high (log-scaled p95). Length also scales with volume.",
  coherence:
    "<b>Color = coherence.</b> Pale→mixed flows, red→nearly unidirectional. Opacity also fades mixed cells.",
};
