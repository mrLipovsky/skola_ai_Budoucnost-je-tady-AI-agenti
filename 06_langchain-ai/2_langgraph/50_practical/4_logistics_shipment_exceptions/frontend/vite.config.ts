import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// On the laptop the dev server sends /api to the backend (uv run server.py).
// In the cluster nginx does the same job (nginx.conf.template), so the app
// always calls /api - no CORS, no URL to change.
export default defineConfig({
  plugins: [react()],
  server: { port: 5184, proxy: { "/api": "http://localhost:8104" } },
});
