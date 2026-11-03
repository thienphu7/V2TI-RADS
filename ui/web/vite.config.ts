import { defineConfig } from "vite";

export default defineConfig({
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api/demo": "http://127.0.0.1:8502" },
  },
});
