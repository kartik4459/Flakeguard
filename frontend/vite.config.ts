import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
const target = process.env.FLAKEGUARD_PROXY_TARGET || "http://127.0.0.1:8000";
const backend = new URL(target);
const localHosts = ["127.0.0.1", "localhost", "[::1]", "::1"];
if (!localHosts.includes(backend.hostname) || !["http:", "https:"].includes(backend.protocol)
    || backend.username || backend.password || backend.pathname !== "/" || backend.search || backend.hash) {
  throw new Error("FLAKEGUARD_PROXY_TARGET must be a loopback origin.");
}
export default defineConfig({
  plugins: [react(), {
    name: "flakeguard-local-only",
    configResolved(config) {
      for (const service of [config.server, config.preview]) {
        if (typeof service.host !== "string" || !localHosts.includes(service.host)) {
          throw new Error("FlakeGuard serves only on loopback.");
        }
      }
    },
  }],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          charts: ["recharts"],
          motion: ["framer-motion"],
          react: ["react", "react-dom", "react-router-dom"],
        },
      },
    },
  },
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy: { "/api": target } },
  preview: { host: "127.0.0.1", port: 4173, strictPort: true, proxy: { "/api": target } },
  test: { environment: "jsdom", globals: true },
});
