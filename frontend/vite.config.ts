import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The backend serves the API on :8000; proxying keeps the browser same-origin in
// development so cookies and CORS behave the same way they will in production.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/health': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
});
