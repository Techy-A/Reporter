import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies /api to this portal's own backend process only.
// `--mode demo` builds the static, server-less demo (relative paths, separate folder).
export default defineConfig(({ mode }) => ({
  base: mode === "demo" ? "./" : "/",
  plugins: [react()],
  server: {
    port: 5171,
    strictPort: true,
    proxy: { "/api": { target: "http://127.0.0.1:8001", changeOrigin: false } },
  },
  preview: { port: 5171, strictPort: true },
  build: { sourcemap: false, outDir: mode === "demo" ? "dist-demo" : "dist" },
}));
