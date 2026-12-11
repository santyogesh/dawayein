import { StrictMode, useEffect, useSyncExternalStore } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { BrowserRouter, Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import {
  Bell, Building2, ClipboardCheck, CreditCard, FileUp, History, IndianRupee, LayoutDashboard, LogOut, Package, Pill,
  QrCode, Settings, ShieldCheck, SlidersHorizontal, Upload,
} from 'lucide-react'
import './index.css'
import { api, auth } from './api'
import Login from './pages/Login'
import { Dashboard, Imports, Inventory, Notifications, Onboard, Profile, PublishPage, PublishHistory, QrPage, AccountSettings } from './pages/owner'
import { AdminPayments, AdminSettings, Billing } from './pages/billing'
import { AdminCompliance, AdminOverview, AdminRegulatory, AdminTenant, AdminTenants } from './pages/admin'

const qc = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: true, staleTime: 10_000 } } })

function useAuth() {
  return useSyncExternalStore(auth.subscribe, () => `${auth.user?.id ?? ''}|${auth.tenantId ?? ''}`)
}

function Shell() {
  useAuth()
  const nav = useNavigate()
  const loc = useLocation()
  const user = auth.user
  const mine = useQuery({ queryKey: ['mine'], queryFn: () => api.get('/api/v1/pharmacies/mine'), enabled: !!user })
  useEffect(() => {
    if (mine.data?.length && !auth.tenantId) auth.setTenant(mine.data[0].tenant_id)
  }, [mine.data])
  if (!user) return <Navigate to="/login" replace />
  const hasTenant = !!mine.data?.length
  const ownerLinks = [
    ['/', 'Dashboard', LayoutDashboard], ['/inventory', 'Medicines', Package], ['/import', 'Bulk upload', FileUp],
    ['/publish', 'Publish stock', Upload], ['/history', 'Publications', History], ['/profile', 'Pharmacy profile', Building2],
    ['/qr', 'QR code', QrCode], ['/notifications', 'Notifications', Bell], ['/billing', 'Plan & payment', CreditCard],
    ['/settings', 'Account', Settings],
  ] as const
  const adminLinks = [
    ['/admin', 'Platform overview', ShieldCheck], ['/admin/tenants', 'Pharmacies', Building2],
    ['/admin/compliance', 'Compliance', ClipboardCheck], ['/admin/regulatory', 'Regulatory config', Settings],
    ['/admin/payments', 'Payments', IndianRupee], ['/admin/settings', 'Platform settings', SlidersHorizontal],
  ] as const
  const link = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-3 rounded-lg px-3 py-2 text-sm ${isActive ? 'bg-brand-soft font-semibold text-brand-dark' : 'text-gray-700 hover:bg-gray-100'}`
  return (
    <div className="flex min-h-screen bg-gray-50">
      <aside className="hidden w-60 shrink-0 border-r border-gray-200 bg-white p-3 md:block">
        <div className="mb-4 flex items-center gap-2 px-2 py-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand text-white"><Pill size={18} aria-hidden /></div>
          <div><p className="font-bold leading-tight">Dawayein</p><p className="text-xs text-gray-500">{user.full_name ?? user.mobile}</p></div>
        </div>
        {hasTenant && mine.data.length > 1 && (
          <select className="mb-3 w-full rounded-lg border border-gray-300 p-2 text-sm" value={auth.tenantId ?? ''}
            onChange={(e) => { auth.setTenant(e.target.value); qc.invalidateQueries() }} aria-label="Pharmacy">
            {mine.data.map((t: any) => <option key={t.tenant_id} value={t.tenant_id}>{t.name}</option>)}
          </select>
        )}
        <nav className="space-y-0.5" aria-label="Main">
          {hasTenant && ownerLinks.map(([to, l, I]) => <NavLink key={to} to={to} end className={link}><I size={17} aria-hidden />{l}</NavLink>)}
          {!hasTenant && !user.is_super_admin && <NavLink to="/onboard" className={link}><Building2 size={17} />Register pharmacy</NavLink>}
          {user.is_super_admin && <p className="px-3 pb-1 pt-4 text-xs font-semibold uppercase text-gray-400">Platform</p>}
          {user.is_super_admin && adminLinks.map(([to, l, I]) => <NavLink key={to} to={to} end className={link}><I size={17} aria-hidden />{l}</NavLink>)}
        </nav>
        <button className="mt-6 flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-gray-600 hover:bg-gray-100"
          onClick={async () => { await api.post('/api/v1/auth/logout').catch(() => {}); auth.set(null); qc.clear(); nav('/login') }}>
          <LogOut size={17} aria-hidden /> Log out
        </button>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-8">
        {mine.isSuccess && !hasTenant && !user.is_super_admin && loc.pathname !== '/onboard' ? <Navigate to="/onboard" /> : <Outlet />}
      </main>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, '')}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Shell />}>
            <Route index element={auth.user?.is_super_admin && !auth.tenantId ? <Navigate to="/admin" /> : <Dashboard />} />
            <Route path="onboard" element={<Onboard />} />
            <Route path="inventory" element={<Inventory />} />
            <Route path="import" element={<Imports />} />
            <Route path="publish" element={<PublishPage />} />
            <Route path="history" element={<PublishHistory />} />
            <Route path="profile" element={<Profile />} />
            <Route path="qr" element={<QrPage />} />
            <Route path="notifications" element={<Notifications />} />
            <Route path="settings" element={<AccountSettings />} />
            <Route path="billing" element={<Billing />} />
            <Route path="admin" element={<AdminOverview />} />
            <Route path="admin/tenants" element={<AdminTenants />} />
            <Route path="admin/tenants/:id" element={<AdminTenant />} />
            <Route path="admin/compliance" element={<AdminCompliance />} />
            <Route path="admin/regulatory" element={<AdminRegulatory />} />
            <Route path="admin/payments" element={<AdminPayments />} />
            <Route path="admin/settings" element={<AdminSettings />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
