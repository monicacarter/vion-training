import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies API + WS to the FastAPI backend on :8000, so the browser
// talks to a single origin and CORS/WS just work in development.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/health": "http://localhost:8000",
      "/personas": "http://localhost:8000",
      "/scenarios": "http://localhost:8000",
      "/objections": "http://localhost:8000",
      "/sessions": "http://localhost:8000",
      "/ws": { target: "ws://localhost:8000", ws: true },
    },
  },
});
