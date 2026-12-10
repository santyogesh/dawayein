import * as SecureStore from 'expo-secure-store'
import Constants from 'expo-constants'

export const API_BASE: string =
  process.env.EXPO_PUBLIC_API_BASE ?? (Constants.expoConfig?.extra as { apiBase?: string } | undefined)?.apiBase ?? 'https://api.dawayein.in'

type Tokens = { access_token: string; refresh_token: string; user: { id: string; mobile: string; full_name: string | null; is_super_admin: boolean } }

let tokens: Tokens | null = null
let tenantId: string | null = null
const listeners = new Set<() => void>()
const KEY = 'dawayein.tokens'

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public body?: any) { super(message) }
}

export const session = {
  /** Tokens are kept in the Android Keystore via expo-secure-store. */
  async load() {
    const raw = await SecureStore.getItemAsync(KEY)
    tokens = raw ? JSON.parse(raw) : null
    tenantId = await SecureStore.getItemAsync(KEY + '.tenant')
    listeners.forEach((l) => l())
  },
  async set(t: Tokens | null) {
    tokens = t
    if (t) await SecureStore.setItemAsync(KEY, JSON.stringify(t))
    else { await SecureStore.deleteItemAsync(KEY); await session.setTenant(null) }
    listeners.forEach((l) => l())
  },
  async setTenant(id: string | null) {
    tenantId = id
    if (id) await SecureStore.setItemAsync(KEY + '.tenant', id)
    else await SecureStore.deleteItemAsync(KEY + '.tenant')
    listeners.forEach((l) => l())
  },
  get user() { return tokens?.user ?? null },
  get tenantId() { return tenantId },
  subscribe(l: () => void) { listeners.add(l); return () => { listeners.delete(l) } },
  snapshot() { return `${tokens?.user.id ?? ''}|${tenantId ?? ''}` },
}

async function refresh() {
  if (!tokens) return false
  const r = await fetch(API_BASE + '/api/v1/auth/refresh', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: tokens.refresh_token }),
  })
  if (!r.ok) { await session.set(null); return false }
  await session.set(await r.json())
  return true
}

export async function request<T = any>(method: string, path: string, body?: unknown): Promise<T> {
  const go = () => {
    const headers: Record<string, string> = { Accept: 'application/json' }
    if (tokens) headers.Authorization = `Bearer ${tokens.access_token}`
    if (tenantId) headers['X-Tenant-ID'] = tenantId
    let payload: any
    if (body instanceof FormData) payload = body
    else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body) }
    return fetch(API_BASE + path, { method, headers, body: payload })
  }
  let r: Response
  try {
    r = await go()
    if (r.status === 401 && tokens && (await refresh())) r = await go()
  } catch {
    throw new ApiError(0, 'offline', 'No internet connection. Please try again.')
  }
  if (!r.ok) {
    const b = await r.json().catch(() => ({}))
    throw new ApiError(r.status, b?.error?.code ?? 'error', b?.error?.message ?? 'Something went wrong', b?.error)
  }
  return r.status === 204 ? (undefined as T) : r.json()
}

export const api = {
  get: <T = any>(p: string) => request<T>('GET', p),
  post: <T = any>(p: string, b?: unknown) => request<T>('POST', p, b),
  patch: <T = any>(p: string, b?: unknown) => request<T>('PATCH', p, b),
  put: <T = any>(p: string, b?: unknown) => request<T>('PUT', p, b),
  del: (p: string) => request('DELETE', p),
  authHeaders: () => ({ Authorization: `Bearer ${tokens?.access_token ?? ''}`, ...(tenantId ? { 'X-Tenant-ID': tenantId } : {}) }),
}

export function fmt(iso?: string | null) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' })
}
