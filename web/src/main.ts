import "maplibre-gl/dist/maplibre-gl.css";
import "./style.css";

import { MapboxOverlay } from "@deck.gl/mapbox";
import { Map as MapLibreMap, LngLatBounds } from "maplibre-gl";

import { BASEMAP_STYLE } from "./basemap";
import { initControls, type ControlsState } from "./controls";
import { parseHexField } from "./hexField";
import { updateLegend } from "./legend";
import type { Hex, HexField, Manifest, RegionEntry } from "./types";
import {
  magnitudeScale,
  sizeScaleForZoom,
  vectorFieldLayer,
} from "./VectorFieldLayer";

const DATA_ROOT = `${import.meta.env.BASE_URL}data/`;

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) {
    throw new Error(`Failed to fetch ${path}: ${res.status} ${res.statusText}`);
  }
  return (await res.json()) as T;
}

function bboxBounds(bbox: RegionEntry["bbox"]): LngLatBounds {
  const [west, south, east, north] = bbox;
  return new LngLatBounds([west, south], [east, north]);
}

function showTooltip(hex: Hex, pixel: [number, number]): void {
  const el = document.getElementById("tooltip");
  if (!el) return;
  el.hidden = false;
  el.style.left = `${pixel[0] + 12}px`;
  el.style.top = `${pixel[1] + 12}px`;
  el.innerHTML = `
    <div><b>${hex.h}</b></div>
    <div>flow: ${hex.mag.toFixed(0)}</div>
    <div>coherence: ${hex.coh.toFixed(2)}</div>
    <div>bearing: ${hex.dir.toFixed(0)}°</div>
  `;
}

function hideTooltip(): void {
  const el = document.getElementById("tooltip");
  if (el) el.hidden = true;
}

async function main(): Promise<void> {
  const manifest = await fetchJson<Manifest>(`${DATA_ROOT}manifest.json`);
  if (manifest.regions.length === 0) {
    throw new Error("Manifest contains no regions — run the pipeline first.");
  }

  const initialRegion = manifest.regions[0]!;
  const map = new MapLibreMap({
    container: "map",
    style: BASEMAP_STYLE,
    bounds: bboxBounds(initialRegion.bbox),
    attributionControl: { compact: true },
  });

  const overlay = new MapboxOverlay({ interleaved: false, layers: [] });
  map.addControl(overlay);

  let currentField: HexField | null = null;
  let currentScale = 1;

  const render = (state: ControlsState): void => {
    if (!currentField) return;
    overlay.setProps({
      layers: [
        vectorFieldLayer({
          hexes: currentField.hexes,
          time: state.time,
          colorMode: state.colorMode,
          magnitudeScale: currentScale,
          sizeScale: sizeScaleForZoom(map.getZoom()),
          onHover: (hex, pixel) => {
            if (hex && pixel) showTooltip(hex, pixel);
            else hideTooltip();
          },
        }),
      ],
    });
    updateLegend(state.colorMode);
  };

  const loadRegion = async (state: ControlsState): Promise<void> => {
    const entry = manifest.regions.find((r) => r.id === state.regionId);
    if (!entry) throw new Error(`Unknown region ${state.regionId}`);

    const res = await fetch(`${DATA_ROOT}${entry.data}`);
    if (!res.ok) {
      throw new Error(
        `Failed to fetch ${entry.data}: ${res.status} ${res.statusText}`,
      );
    }
    currentField = parseHexField(await res.arrayBuffer());
    currentScale = magnitudeScale(currentField.hexes);
    map.fitBounds(bboxBounds(entry.bbox), { padding: 20, duration: 600 });
    render(state);
  };

  const state: ControlsState = {
    regionId: initialRegion.id,
    time: "morning",
    colorMode: "direction",
  };

  initControls(manifest, state, {
    onChange: (next) => {
      const regionChanged = next.regionId !== state.regionId;
      Object.assign(state, next);
      if (regionChanged) {
        void loadRegion(state);
      } else {
        render(state);
      }
    },
  });

  await new Promise<void>((resolve) => map.once("load", () => resolve()));
  await loadRegion(state);

  // Re-render on zoom so arrow sizes track the current view. `zoom` fires
  // continuously during gestures; deck.gl is fine with that — only sizeScale
  // (a uniform) changes, not the per-instance accessors.
  map.on("zoom", () => render(state));
}

main().catch((err) => {
  console.error(err);
  const el = document.getElementById("controls");
  if (el) {
    const msg = document.createElement("div");
    msg.style.color = "#fca5a5";
    msg.style.marginTop = "8px";
    msg.textContent = `Error: ${err.message}`;
    el.append(msg);
  }
});
