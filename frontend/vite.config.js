import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev serves index.html and proxies /api to Django. The build is a library:
// one self-contained IIFE with React bundled in, written into the main app's
// static dir. The production entry imports no CSS; base.html serves main.css.
export default defineConfig(({ command }) => ({
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
    },
  },
  build: {
    outDir: "../main_app/static/brand",
    emptyOutDir: true,
    lib: {
      entry: "src/mount.jsx",
      formats: ["iife"],
      name: "BrandList",
      fileName: () => "brand-list.js",
    },
  },
  // React reads process.env.NODE_ENV; a library build does not define it on its own.
  define: command === "build" ? { "process.env.NODE_ENV": JSON.stringify("production") } : {},
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./vitest.setup.js",
  },
}));
