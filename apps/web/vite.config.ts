import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
const apiProxy = {
  "/api": {
    target: process.env.NIVARAN_LOCAL_API || "http://127.0.0.1:8000",
    ws: true,
  },
};
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: apiProxy,
  },
  preview: {
    proxy: apiProxy,
  },
  build: { sourcemap: false },
});
