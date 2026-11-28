import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const api = { protocol: "http:", host: "127.0.0.1", port: "8000" };

export default defineConfig({
  base: "/town/",
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: api, changeOrigin: true },
      "/ws": { target: api, ws: true, changeOrigin: true },
    },
  },
  build: { outDir: "dist", emptyOutDir: true },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
