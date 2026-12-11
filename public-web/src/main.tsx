import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, MemoryRouter, Route, Routes } from 'react-router-dom'
import './index.css'
import PharmacyPage from './pages/PharmacyPage'
import Home from './pages/Home'
import Pricing from './pages/Pricing'

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 60_000, retry: 1, refetchOnWindowFocus: false } } })

async function boot() {
  if (import.meta.env.MODE === 'demo') {
    const demo = await import('./demo-data.json')
    window.__DAWAYEIN_DEMO__ = demo.default as never
  }
  const Router = window.__DAWAYEIN_DEMO__ ? MemoryRouter : BrowserRouter
  const routerProps = window.__DAWAYEIN_DEMO__ ? { initialEntries: [`/${window.__DAWAYEIN_DEMO__.pharmacy.slug}`] } : {}
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <QueryClientProvider client={qc}>
        <Router {...(routerProps as object)}>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/pricing" element={<Pricing />} />
            {/* Live pharmacy pages are server-rendered by the backend (/{slug}, /{slug}/stock, ...).
                This SPA version is kept for the offline single-file demo build. */}
            <Route path="/:slug" element={<PharmacyPage />} />
          </Routes>
        </Router>
      </QueryClientProvider>
    </StrictMode>,
  )
}
boot()
