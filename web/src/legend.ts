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
  volume:
    "linear-gradient(to right, rgb(195,215,230), rgb(80,130,200), rgb(140,70,175), rgb(205,55,75), rgb(135,25,35))",
  coherence:
    "linear-gradient(to right, rgb(195,215,230), rgb(80,130,200), rgb(140,70,175), rgb(205,55,75), rgb(135,25,35))",
};

// Size and opacity encode the same thing in every mode (size = flow volume,
// opacity = coherence); only color changes meaning. Repeating that across
// captions makes mode-switching easier to reason about.
const LEGEND_TEXT: Record<ColorMode, string> = {
  direction:
    "<b>Color = bearing</b> (red→east, green→north, cyan→west, magenta→south). " +
    "<b>Size = flow volume.</b> <b>Opacity = coherence</b> (faint = directions cancel).",
  volume:
    "<b>Color = flow volume</b> (pale→few workers, red→many; log-scaled to p95). " +
    "<b>Size = flow volume.</b> <b>Opacity = coherence.</b>",
  coherence:
    "<b>Color = coherence</b> (pale→flows cancel, red→nearly unidirectional). " +
    "<b>Size = flow volume.</b> <b>Opacity = coherence.</b>",
};
