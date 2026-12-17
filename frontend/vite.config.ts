import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Backend serves the API on :8000. In Docker, proxy to the `web` service;
// locally, falls back to 127.0.0.1:8000 so same-origin dev works out of the box.
const API_BASE = process.env.VITE_API_BASE ?? 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: API_BASE, changeOrigin: true },
      '/health': { target: API_BASE, changeOrigin: true },
    },
  },
});
