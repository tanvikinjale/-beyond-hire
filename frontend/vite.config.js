import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    // Send API calls to the FastAPI backend, so the browser sees one address and login cookies work
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
