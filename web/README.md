# Web

Vite + TypeScript static site. MapLibre basemap, deck.gl `IconLayer` arrow
field overlay. Data is loaded from `public/data/`: `manifest.json` plus one
packed `hex-field-r{N}.bin` per region per H3 resolution (schema in
`../pipeline/README.md`), produced by the `pipeline/` scripts. The frontend
picks among LODs by zoom — coarser cells at lower zooms keep the field
legible at metro overview scale.

## Dev

```
npm install
npm run dev
```

The dev server expects `public/data/manifest.json` and at least one region's
per-LOD `hex-field-r{N}.bin` files to exist. Generate them by running the
pipeline first — see `../pipeline/README.md`.

## Build

```
npm run build
npm run preview
```

`vite.config.ts` sets `base` to `/commuting-direction-map/` to match the
GitHub Pages subpath. For a different host, set `VITE_BASE=/` (or whatever
prefix) in the environment.

## Entry points

- `src/main.ts` — app bootstrap: creates the MapLibre map, loads the manifest,
  attaches the deck.gl overlay, wires controls, and syncs URL hash state.
- `src/VectorFieldLayer.ts` — builds the deck.gl `IconLayer` for a hex field.
- `src/controls.ts` — binds the region dropdown, AM/PM toggle, and color-mode
  toggle.
- `src/colormap.ts` — maps a hex to RGBA per color mode (direction / volume
  / coherence).
- `src/legend.ts` — updates the legend swatch + caption to match the current
  color mode.
- `src/urlState.ts` — encodes/decodes app state in the URL hash so a link
  reproduces region, time, color mode, and viewport.
- `src/hexField.ts` — reads `hex-field.bin` (header + record layout matches
  `pipeline/build_hex_field.py`).
- `src/arrow.ts` — draws the arrow sprite to a canvas at runtime (no binary
  asset to ship).
- `src/basemap.ts` — MapLibre raster style pointed at Carto's dark basemap.
- `src/types.ts` — shared data types.
