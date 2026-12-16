import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const backendUrl = (process.env.TREEGUARD_FASTAPI_URL || 'http://127.0.0.1:8001').trim().replace(/\/$/, '');
const rawViteApiUrl = (process.env.VITE_API_URL || '').trim();
// Do not allow localhost in client-side bundle in cloud/preview environment
const safeClientApiUrl = rawViteApiUrl.includes('localhost') || rawViteApiUrl.includes('127.0.0.1')
  ? ''
  : rawViteApiUrl;

export default defineConfig({
  plugins: [react(), tailwindcss()],
  define: {
    'import.meta.env.VITE_API_URL': JSON.stringify(safeClientApiUrl),
  },
  server: {
    port: 3000,
    host: '0.0.0.0',
    allowedHosts: true,
    proxy: {
      '/api': {
        target: backendUrl,
        changeOrigin: true,
      },
      '/ws': {
        target: backendUrl.replace(/^http/, 'ws'),
        ws: true,
      },
    },
  },
  preview: {
    port: 3000,
    host: '0.0.0.0',
    allowedHosts: true,
  },
});
