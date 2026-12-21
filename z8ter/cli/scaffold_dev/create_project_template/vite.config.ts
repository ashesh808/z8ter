import { defineConfig } from "vite";
import solid from "@solidjs/vite-plugin";
import path from "node:path";

export default defineConfig({
  plugins: [solid()],
  appType: "custom",
  base: "/static/js",
  build: {
    outDir: "static/js",
    assetsDir: "assets",
    sourcemap: true,
    manifest: true,
    rolldownOptions: {
      input: path.resolve(import.meta.dirname, "src/ts/app.ts"),
    },
  },
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "src/ts")
    },
  },
});
