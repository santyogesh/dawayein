/** Authenticated API client shared by all dashboard pages. Tokens live in memory + sessionStorage only. */
export const BASE = import.meta.env.VITE_API_BASE ?? ''

export type User = { id: string; mobile: string; full_name: string | null; is_super_admin: boolean }
type Tokens = { access_token: string; refresh_token: string; user: User }

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public body?: any) {
    super(message)
  }
}

let tokens: Tokens | null = JSON.parse(sessionStorage.getItem('dw_tokens') ?? 'null')
let tenantId: string | null = sessionStorage.getItem('dw_tenant')
const listeners = new Set<() => void>()

export const auth = {
  get user() { return tokens?.user ?? null },
  get tenantId() { return tenantId },
  setTenant(id: string | null) {
    tenantId = id
    id ? sessionStorage.setItem('dw_tenant', id) : sessionStorage.removeItem('dw_tenant')
    listeners.forEach((l) => l())
  },
  set(t: Tokens | null) {
    tokens = t
    t ? sessionStorage.setItem('dw_tokens', JSON.stringify(t)) : sessionStorage.removeItem('dw_tokens')
    if (!t) auth.setTenant(null)
    listeners.forEach((l) => l())
  },
  subscribe(l: () => void) { listeners.add(l); return () => { listeners.delete(l) } },
}

async function refresh(): Promise<boolean> {
  if (!tokens) return false
  const r = await fetch(BASE + '/api/v1/auth/refresh', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: tokens.refresh_token }),
  })
  if (!r.ok) { auth.set(null); return false }
  auth.set(await r.json())
  return true
}

export async function request<T = any>(method: string, path: string, body?: unknown, raw = false): Promise<T> {
  const doFetch = () => {
    const headers: Record<string, string> = {}
    if (tokens) headers.Authorization = `Bearer ${tokens.access_token}`
    if (tenantId) headers['X-Tenant-ID'] = tenantId
    let payload: BodyInit | undefined
    if (body instanceof FormData) payload = body
    else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body) }
    return fetch(BASE + path, { method, headers, body: payload })
  }
  let r = await doFetch()
  if (r.status === 401 && tokens && (await refresh())) r = await doFetch()
  if (!r.ok) {
    const b = await r.json().catch(() => ({}))
    throw new ApiError(r.status, b?.error?.code ?? 'error', b?.error?.message ?? `Request failed (${r.status})`, b?.error)
  }
  if (raw) return r.blob() as Promise<T>
  if (r.status === 204) return undefined as T
  return r.json()
}

export const api = {
  get: <T = any>(p: string) => request<T>('GET', p),
  post: <T = any>(p: string, b?: unknown) => request<T>('POST', p, b),
  patch: <T = any>(p: string, b?: unknown) => request<T>('PATCH', p, b),
  put: <T = any>(p: string, b?: unknown) => request<T>('PUT', p, b),
  del: (p: string) => request('DELETE', p),
  async download(p: string, filename: string) {
    const blob = await request<Blob>('GET', p, undefined, true)
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = filename
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  },
}

export function fmt(iso?: string | null, time = true) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', ...(time ? { hour: 'numeric', minute: '2-digit' } : {}), timeZone: 'Asia/Kolkata' })
}
