# Web

Vite + TypeScript static site. MapLibre basemap, deck.gl `IconLayer` arrow
field overlay. All data is loaded from `public/data/` as static JSON produced
by the `pipeline/` scripts.

## Dev

```
npm install
npm run dev
```

The dev server expects `public/data/manifest.json` and at least one region's
`hex-field.json` to exist. Generate them by running the pipeline first — see
`../pipeline/README.md`.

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
  attaches the deck.gl overlay, and wires controls.
- `src/VectorFieldLayer.ts` — builds the deck.gl `IconLayer` for a hex field.
- `src/controls.ts` — binds the region dropdown and AM/PM toggle.
- `src/arrow.ts` — draws the arrow sprite to a canvas at runtime (no binary
  asset to ship).
- `src/basemap.ts` — MapLibre raster style pointed at Carto's dark basemap.
- `src/types.ts` — shared data types.
