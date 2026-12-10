import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
afterEach(cleanup)
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import PharmacyPage from '../pages/PharmacyPage'
import demo from '../demo-data.json'

function mount(overrides: Record<string, unknown> = {}) {
  const pharmacy = { ...demo.pharmacy, ...overrides }
  window.__DAWAYEIN_DEMO__ = { pharmacy, stock: demo.stock } as never
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/sant-medical']}>
        <Routes><Route path="/:slug" element={<PharmacyPage />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('public pharmacy page', () => {
  it('renders licence, pharmacist and stock', async () => {
    mount()
    expect(await screen.findByRole('heading', { name: 'Sant Medical' })).toBeTruthy()
    expect(screen.getByText(demo.pharmacy.licence!.number)).toBeTruthy()
    expect(await screen.findByText('Dolo 650')).toBeTruthy()
    expect(screen.getByText(/DEMO PAGE/)).toBeTruthy()
  })
  it('never presents stale stock as current', async () => {
    mount({ stock: { ...demo.pharmacy.stock, freshness: { status: 'overdue', overdue_by_days: 4, next_due_at: null, interval_days: 7 } } })
    expect(await screen.findByText(/out of date \(overdue by 4 days\)/)).toBeTruthy()
    expect(screen.queryByText('Stock list is up to date')).toBeNull()
  })
})
