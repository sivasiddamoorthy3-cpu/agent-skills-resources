import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'path'

// Backend API port — override with VITE_API_PORT env var.
//   Local dev (default): 8089   →  uvicorn ... --port 8089
//   Docker Compose:      8089   →  docker-compose maps 8089:8000
const apiPort = process.env.VITE_API_PORT || '8089'
const apiTarget = `http://localhost:${apiPort}`
const wsTarget = `ws://localhost:${apiPort}`

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: true,
      },
      '/ws': {
        target: wsTarget,
        ws: true,
      },
      '/health': {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
})
