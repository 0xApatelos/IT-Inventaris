import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// E2E runs its own server pair on different ports (backend/e2e/conftest.py);
// the defaults below are what local development uses.
const backendPort = process.env.E2E_BACKEND_PORT ?? "8000";
const frontendPort = Number(process.env.E2E_FRONTEND_PORT ?? 5173);

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // The sandbox preview proxies an external host, so the dev server must
    // accept any Host and bind all interfaces. The BACKEND stays on loopback:
    // the browser only ever calls same-origin relative /api URLs, which this
    // proxy forwards to 127.0.0.1:<backendPort>.
    host: "0.0.0.0",
    port: frontendPort,
    strictPort: true,
    allowedHosts: true,
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${backendPort}`,
        changeOrigin: false,
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
  },
});
