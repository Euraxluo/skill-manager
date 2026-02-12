import path from 'path';
import fs from 'fs';
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '');
  return {
    plugins: [
      react(),
      {
        name: 'office-viewer-assets',
        configureServer(server) {
          server.middlewares.use((req, res, next) => {
            // Check if request is for x2t files
            if (req.url?.startsWith('/x2t-1/') || req.url?.startsWith('/x2t/')) {
              // Handle .js and .wasm files which are Brotli compressed
              if (req.url.endsWith('.js')) {
                res.setHeader('Content-Type', 'application/javascript');
                res.setHeader('Content-Encoding', 'br');
              } else if (req.url.endsWith('.wasm')) {
                res.setHeader('Content-Type', 'application/wasm');
                res.setHeader('Content-Encoding', 'br');
              }
            }
            next();
          });
        }
      }
    ],
    define: {
      'process.env.API_KEY': JSON.stringify(env.GEMINI_API_KEY),
      'process.env.GEMINI_API_KEY': JSON.stringify(env.GEMINI_API_KEY)
    },
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
      },
      dedupe: ['react', 'react-dom']
    },
    optimizeDeps: {
      exclude: ['@smartdata/office-viewer']
    },
    server: {
      port: 3000,
      host: '0.0.0.0',
      fs: {
        allow: ['..']
      },
      proxy: {
        '/v1': { target: 'http://127.0.0.1:8000', changeOrigin: true },
        '/health': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      }
    }
  };
});
