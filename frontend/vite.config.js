import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The FastAPI backend runs on :8010; the dev server proxies API + image requests to it.
const backend = "http://localhost:8010";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/test/setup.js",
    css: false,
  },
  server: {
    port: 5180,
    host: true, // listen on the local network so phones on the same Wi-Fi can open it
    strictPort: true,
    proxy: {
      "/api": backend,
      "/images": backend,
      "/eval-assets": backend,
    },
  },
});
