import type { ColorMode } from "./colormap";
import type { TimeOfDay } from "./types";

/** Hash-fragment state encoding. We use the URL hash (not the query string)
 *  because the site is statically hosted on GitHub Pages — hash params are
 *  pure client state and never reach the server. `replaceState` keeps the
 *  back button uncluttered. */

const VALID_TIMES: readonly TimeOfDay[] = ["morning", "evening"];
const VALID_COLORS: readonly ColorMode[] = ["direction", "volume", "coherence"];

export interface UrlState {
  regionId?: string;
  time?: TimeOfDay;
  colorMode?: ColorMode;
  view?: { lng: number; lat: number; zoom: number };
}

export interface FullUrlState {
  regionId: string;
  time: TimeOfDay;
  colorMode: ColorMode;
  view: { lng: number; lat: number; zoom: number };
}

/** Parse the current `location.hash`. Returns an empty object on first load
 *  or if no keys are present. Unknown / malformed values are silently dropped
 *  so a tweaked URL falls back to defaults rather than throwing. */
export function readUrlState(): UrlState {
  const hash = window.location.hash.replace(/^#/, "");
  if (!hash) return {};

  const params = new URLSearchParams(hash);
  const state: UrlState = {};

  const region = params.get("region");
  if (region) state.regionId = region;

  const time = params.get("time");
  if (time && (VALID_TIMES as readonly string[]).includes(time)) {
    state.time = time as TimeOfDay;
  }

  const color = params.get("color");
  if (color && (VALID_COLORS as readonly string[]).includes(color)) {
    state.colorMode = color as ColorMode;
  }

  const lng = Number.parseFloat(params.get("lng") ?? "");
  const lat = Number.parseFloat(params.get("lat") ?? "");
  const zoom = Number.parseFloat(params.get("z") ?? "");
  if (Number.isFinite(lng) && Number.isFinite(lat) && Number.isFinite(zoom)) {
    state.view = { lng, lat, zoom };
  }

  return state;
}

/** Serialize `state` into the URL hash via `history.replaceState`.
 *
 *  Coordinates are rounded to 4 decimals (~11 m at the equator — plenty for
 *  sharing a hex of interest) and zoom to 2 decimals so the URL doesn't
 *  jitter on sub-pixel pan/zoom drift. */
export function writeUrlState(state: FullUrlState): void {
  const params = new URLSearchParams();
  params.set("region", state.regionId);
  params.set("time", state.time);
  params.set("color", state.colorMode);
  params.set("lng", state.view.lng.toFixed(4));
  params.set("lat", state.view.lat.toFixed(4));
  params.set("z", state.view.zoom.toFixed(2));

  const next = `${window.location.pathname}${window.location.search}#${params.toString()}`;
  window.history.replaceState(null, "", next);
}
