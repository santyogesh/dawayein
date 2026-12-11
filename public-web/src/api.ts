export type Freshness = {
  status: 'never' | 'current' | 'due' | 'overdue'
  next_due_at: string | null
  overdue_by_days: number | null
  interval_days: number
}

export type PublicPharmacy = {
  slug: string
  url: string
  is_demo: boolean
  category: string
  name: string
  licence_holder_name: string | null
  licence_holder_address: string | null
  address: { line: string | null; locality: string | null; district: string | null; state: string; pincode: string | null }
  geo: { lat: number; lng: number } | null
  phone: string | null
  whatsapp: string | null
  business_hours: Record<string, string> | null
  gstin: string | null
  logo_url: string | null
  profile_verification: string
  licence: { number: string; form: string | null; issuing_authority: string | null; valid_until: string | null; verification_status: string } | null
  pharmacists: {
    name: string
    registration_number: string
    pharmacy_council: string
    qualification: string | null
    photo_url: string | null
    is_primary: boolean
    verification_status: string
  }[]
  prices_shown?: string[]
  theme?: { primary: string; accent: string | null; header_style: 'solid' | 'gradient'; banner_text: string | null } | null
  stock: { last_published_at: string | null; version: number | null; item_count: number; available_count: number; freshness: Freshness }
  disclaimer: string
}

export type StockItem = {
  name: string
  brand_name: string | null
  generic_name: string | null
  composition: string | null
  strength: string | null
  dosage_form: string | null
  pack_size: string | null
  manufacturer: string | null
  availability: 'available' | 'low_stock' | 'out_of_stock'
  mrp: string | null
  ptr: string | null
  published_at: string
}

export type StockPage = {
  show_prices?: boolean
  publication: { version: number; published_at: string; item_count: number } | null
  items: StockItem[]
  total: number
  page: number
  page_size: number
  manufacturers: string[]
}

export type Plan = {
  code: string
  name: string
  price_inr: number
  period: string
  tagline: string
  highlights: string[]
}

export type StockQuery = { q?: string; manufacturer?: string; availability?: string; page?: number }

const BASE = import.meta.env.VITE_API_BASE ?? ''

declare global {
  interface Window {
    __DAWAYEIN_DEMO__?: { pharmacy: PublicPharmacy; stock: StockPage }
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(BASE + path, { headers: { Accept: 'application/json' } })
  if (!r.ok) {
    const body = await r.json().catch(() => null)
    throw new ApiError(r.status, body?.error?.message ?? 'Something went wrong')
  }
  return r.json()
}

/** Demo builds embed a published snapshot exported from the real backend and filter it locally. */
function demoStock(q: StockQuery): StockPage {
  const all = window.__DAWAYEIN_DEMO__!.stock
  const s = (q.q ?? '').toLowerCase()
  let items = all.items.filter(
    (i) =>
      !s ||
      [i.name, i.brand_name, i.generic_name, i.composition].some((v) => (v ?? '').toLowerCase().includes(s)),
  )
  if (q.manufacturer) items = items.filter((i) => i.manufacturer === q.manufacturer)
  if (q.availability === 'in_stock') items = items.filter((i) => i.availability !== 'out_of_stock')
  else if (q.availability) items = items.filter((i) => i.availability === q.availability)
  const page = q.page ?? 1
  return { ...all, items: items.slice((page - 1) * 50, page * 50), total: items.length, page, page_size: 50 }
}

export const api = {
  plans: () => get<Plan[]>('/api/v1/public/plans'),
  pharmacy: (slug: string) =>
    window.__DAWAYEIN_DEMO__
      ? Promise.resolve(window.__DAWAYEIN_DEMO__.pharmacy)
      : get<PublicPharmacy>(`/api/v1/public/pharmacies/${encodeURIComponent(slug)}`),
  stock: (slug: string, q: StockQuery) => {
    if (window.__DAWAYEIN_DEMO__) return Promise.resolve(demoStock(q))
    const p = new URLSearchParams()
    Object.entries(q).forEach(([k, v]) => v !== undefined && v !== '' && p.set(k, String(v)))
    return get<StockPage>(`/api/v1/public/pharmacies/${encodeURIComponent(slug)}/stock?${p}`)
  },
}
