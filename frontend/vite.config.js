import process from 'node:process'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // The page and the API share one address in Docker; this does the same for "npm run dev"
  server: { proxy: { '/api': process.env.API_URL || 'http://127.0.0.1:8000' } },
})
