import { defineConfig } from "vite";

// GitHub Pages serves from /<repo>/; override with VITE_BASE for custom hosts.
const base = process.env.VITE_BASE ?? "/commuting-direction-map/";

export default defineConfig({
  base,
  server: {
    port: 5173,
  },
  build: {
    target: "es2022",
    sourcemap: true,
  },
});
