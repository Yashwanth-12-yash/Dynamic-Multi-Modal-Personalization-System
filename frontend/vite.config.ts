import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backendTarget = process.env.VITE_PROXY_TARGET || "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: backendTarget,
        changeOrigin: true,
      },
      "/assets": {
        target: backendTarget,
        changeOrigin: true,
      },
      "/metrics": {
        target: backendTarget,
        changeOrigin: true,
      },
    },
  },
});
