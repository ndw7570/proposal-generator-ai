import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const mockup = mode === 'mock';
  return {
    plugins: [react()],
    base: mockup ? './' : '/',
    server: {
      port: 5173,
      proxy: {
        '/api': 'http://127.0.0.1:8015',
      },
    },
    build: mockup
      ? {
          outDir: 'dist-mock',
          assetsInlineLimit: Number.MAX_SAFE_INTEGER,
          cssCodeSplit: false,
          chunkSizeWarningLimit: 20000,
        }
      : {
          chunkSizeWarningLimit: 1000,
        },
  };
});
