import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// Served under /dashboard on the shared domain (see root vercel.json).
// Output goes to dist/dashboard so the files sit at the same paths the browser requests.
export const BASE = '/dashboard/'

export default defineConfig({
  base: BASE,
  plugins: [react(), tailwindcss()],
  build: { outDir: 'dist/dashboard', emptyOutDir: true },
  server: { port: 5174, proxy: { '/api': 'http://localhost:8000' } },
  test: { environment: 'jsdom' },
})
