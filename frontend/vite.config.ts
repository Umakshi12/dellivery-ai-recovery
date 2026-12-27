import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Keep local frontend requests same-origin and forward API traffic to FastAPI.
// This avoids a missing VITE_API_BASE_URL silently sending requests to Vite (5173).
export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/health": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/docs": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/openapi.json": { target: "http://127.0.0.1:8000", changeOrigin: true }
    }
  }
});
