import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, "..", "");
  const apiBaseUrl = env.VITE_API_BASE_URL?.trim();

  if (mode === "production") {
    if (!apiBaseUrl) {
      throw new Error("VITE_API_BASE_URL is required for production builds");
    }
    const match = /^https?:\/\/([^/]+)(\/.*)?$/i.exec(apiBaseUrl);
    if (!match) {
      throw new Error("VITE_API_BASE_URL must be an absolute API URL");
    }
    const protocol = apiBaseUrl.slice(0, apiBaseUrl.indexOf(":")).toLowerCase();
    const host = match[1].split(":")[0].toLowerCase();
    const path = (match[2] || "/").replace(/\/+$/, "");
    const isLocal = ["localhost", "127.0.0.1"].includes(host);
    if (protocol !== "https" && !isLocal) {
      throw new Error("VITE_API_BASE_URL must use HTTPS outside local development");
    }
    if (!path.endsWith("/api/v1")) {
      throw new Error("VITE_API_BASE_URL must point to the /api/v1 backend route");
    }
  }

  return {
    plugins: [react()],
    envDir: "..",
    server: {
      port: 5173,
      host: true,
    },
  };
});
