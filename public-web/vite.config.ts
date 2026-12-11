import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { viteSingleFile } from 'vite-plugin-singlefile'

// `--mode demo` builds a single self-contained HTML file with the demo snapshot embedded.
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss(), ...(mode === 'demo' ? [viteSingleFile()] : [])],
  build: { outDir: mode === 'demo' ? 'dist-demo' : 'dist', target: 'es2019' },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://localhost:8000',
      // Pharmacy pages (/<slug>, /<slug>/stock, ...) are server-rendered by the backend, as on Vercel.
      '^/(?!src/|node_modules/|@|assets/|pricing$)[a-z0-9][a-z0-9-]{2,}(/.*)?$': 'http://localhost:8000',
    },
  },
  test: { environment: 'jsdom' },
}))
