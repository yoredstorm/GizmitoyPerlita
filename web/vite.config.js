import { readFileSync } from "node:fs";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const { version } = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8"));

export default defineConfig({
  plugins: [
    react(),
    { name: "gp-version", transformIndexHtml: { order: "pre", handler: (html) => html.replaceAll("%GP_VERSION%", version) } },
  ],
  base: "/",
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/assets": "http://127.0.0.1:8000",
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    // FastAPI already serves portraits and effects from /assets.
    assetsDir: "ui",
  },
});
