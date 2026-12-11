import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, Circle, Download, ExternalLink, FileUp, Plus, QrCode, Search, Trash2, Upload, UserPlus } from 'lucide-react'
import { api, auth, fmt, request } from '../api'
import { Badge, BarList, Button, Card, Empty, ErrorBox, Field, PageHeader, RulesChecklist, Stat, Table, actionLabel, freshTone, stockTone } from '../ui'

const FRESH_LABEL: Record<string, string> = { current: 'Up to date', due: 'Due soon', overdue: 'Overdue', never: 'Never published' }

// ------------------------------------------------------------------ dashboard
export function Dashboard() {
  const d = useQuery({ queryKey: ['dashboard'], queryFn: () => api.get('/api/v1/pharmacies/me/dashboard'), refetchInterval: 30_000 })
  const ins = useQuery({ queryKey: ['insights'], queryFn: () => api.get('/api/v1/pharmacies/me/insights'), refetchInterval: 60_000 })
  const rules = useQuery({ queryKey: ['compliance'], queryFn: () => api.get('/api/v1/pharmacies/me/compliance'), retry: false })
  if (!d.data) return <ErrorBox error={d.error} />
  const x = d.data
  const y = ins.data
  const licDays = y?.licence_valid_until ? Math.ceil((new Date(y.licence_valid_until).getTime() - Date.now()) / 86_400_000) : null
  const wk = (w: string) => new Date(w).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{x.pharmacy_name}</h1>
          <a href={x.public_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sm text-accent">{x.public_url}<ExternalLink size={14} /></a>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/import"><Button variant="secondary"><FileUp size={16} />Upload stock file</Button></Link>
          <Link to="/publish"><Button className="min-h-12 px-6 text-base"><Upload size={18} />Publish weekly stock</Button></Link>
        </div>
      </div>
      {x.tenant_status !== 'active' && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          Your pharmacy is <strong>{x.tenant_status.replace('_', ' ')}</strong>. Your public page goes live once the Dawayein team approves your registration.
        </div>
      )}
      <div className={`flex items-center gap-3 rounded-xl border p-4 ${x.freshness.status === 'current' ? 'border-emerald-200 bg-emerald-50' : 'border-red-200 bg-red-50'}`}>
        {x.freshness.status === 'current' ? <CheckCircle2 className="text-emerald-700" /> : <AlertTriangle className="text-red-700" />}
        <div className="text-sm">
          <p className="font-semibold">Stock status: {FRESH_LABEL[x.freshness.status]}</p>
          <p>Last published {fmt(x.last_published_at)}{x.freshness.next_due_at && <> · Next update due <strong>{fmt(x.freshness.next_due_at)}</strong></>}</p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Link to="/inventory"><Stat label="Total medicines" value={x.total_medicines} /></Link>
        <Link to="/inventory?status=available"><Stat label="Available" value={x.available_medicines} tone="green" /></Link>
        <Link to="/alerts"><Stat label="Low stock" value={y?.low_stock_count ?? '…'} tone="amber" /></Link>
        <Link to="/alerts"><Stat label="Out of stock" value={x.out_of_stock_medicines} tone="red" /></Link>
        <Link to="/publish"><Stat label="Changes awaiting publication" value={x.changes_awaiting_publication} tone="amber" /></Link>
        <Link to="/alerts"><Stat label="Batches expiring (90 days)" value={y?.expiring.length ?? '…'} tone="red" /></Link>
        <Link to="/history"><Stat label="Published versions" value={x.last_version} tone="blue" /></Link>
        <Link to="/notifications"><Stat label="Unread notifications" value={x.unread_notifications} /></Link>
      </div>
      {y && (
        <>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Weekly publishing record" className="lg:col-span-2">
              <p className="mb-3 text-sm text-gray-600">Published in <strong>{y.weeks_published} of the last {y.weeks} weeks</strong>{y.streak_weeks > 0 && <> · current streak <strong>{y.streak_weeks} {y.streak_weeks === 1 ? 'week' : 'weeks'}</strong></>}.</p>
              <ol className="grid grid-cols-6 gap-1.5 sm:grid-cols-12" aria-label="Weeks published">
                {y.timeline.map((w: any, i: number) => (
                  <li key={w.week} title={`Week of ${wk(w.week)}: ${w.published ? `published (${w.items} medicines)` : w.before_joining ? 'before you joined' : 'not published'}`}
                    className={`flex h-12 flex-col items-center justify-center rounded-lg border text-xs ${w.published ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : w.before_joining ? 'border-gray-100 bg-gray-50 text-gray-300' : i === y.timeline.length - 1 ? 'border-dashed border-gray-300 text-gray-500' : 'border-red-200 bg-red-50 text-red-700'}`}>
                    {w.published ? <CheckCircle2 size={16} aria-hidden /> : w.before_joining ? <span aria-hidden>–</span> : <Circle size={16} aria-hidden />}
                    <span>{wk(w.week)}</span>
                  </li>))}
              </ol>
              <p className="mt-2 text-xs text-gray-500">Green = published that week. Red = missed. Grey = before you joined. The last box is this week.</p>
            </Card>
            <Card title="Ready to publish?">
              {y.readiness.issues.length === 0 ? <p className="flex items-center gap-2 text-sm text-emerald-700"><CheckCircle2 size={18} />Profile complete. You can publish any time.</p> : (
                <ul className="space-y-2 text-sm">{y.readiness.issues.map((i: any) => (
                  <li key={i.code} className="flex gap-2"><AlertTriangle size={16} className={`mt-0.5 shrink-0 ${i.blocking ? 'text-red-600' : 'text-amber-600'}`} /><span>{i.message}{!i.blocking && <span className="text-gray-500"> (recommended)</span>}</span></li>))}
                </ul>)}
              {y.readiness.issues.length > 0 && <Link to="/profile" className="mt-3 inline-block text-sm font-semibold text-accent">Complete profile</Link>}
              {licDays !== null && licDays <= 60 && <p className={`mt-3 rounded-lg p-2 text-sm ${licDays < 0 ? 'bg-red-50 text-red-800' : 'bg-amber-50 text-amber-900'}`}>Drug licence {licDays < 0 ? 'expired' : `expires in ${licDays} days`} ({y.licence_valid_until}).</p>}
            </Card>
          </div>
          {rules.data && <Card title="UP FSDA rules: what still needs doing" actions={<Link to="/compliance" className="text-sm text-accent">Full checklist</Link>}><RulesChecklist data={rules.data} compact /></Card>}
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Running low" actions={<Link to="/alerts" className="text-sm text-accent">All alerts</Link>}>
              {y.low_stock.length === 0 ? <Empty>Nothing running low.</Empty> : (
                <ul className="divide-y divide-gray-100 text-sm">{y.low_stock.slice(0, 6).map((m: any) => <li key={m.id} className="flex justify-between py-1.5"><span>{m.name} <span className="text-gray-500">{m.strength}</span></span><Badge tone="amber">{m.quantity} left</Badge></li>)}</ul>)}
            </Card>
            <Card title="Expiring soon" actions={<Link to="/alerts" className="text-sm text-accent">All alerts</Link>}>
              {y.expiring.length === 0 ? <Empty>No batches expire in the next 90 days.</Empty> : (
                <ul className="divide-y divide-gray-100 text-sm">{y.expiring.slice(0, 6).map((b: any) => <li key={b.medicine_id + b.batch_number} className="flex justify-between py-1.5"><span>{b.name} <span className="text-gray-500">#{b.batch_number}</span></span><Badge tone={b.expired ? 'red' : 'amber'}>{b.expired ? 'expired' : b.expiry_date}</Badge></li>)}</ul>)}
            </Card>
            <Card title="Recent activity" actions={<Link to="/activity" className="text-sm text-accent">All</Link>}>
              {y.recent_activity.length === 0 ? <Empty>No activity yet.</Empty> : (
                <ul className="space-y-2 text-sm">{y.recent_activity.slice(0, 6).map((a: any, i: number) => <li key={i}>{actionLabel(a.action)}<div className="text-xs text-gray-500">{a.actor ?? 'system'} · {fmt(a.created_at)}</div></li>)}</ul>)}
            </Card>
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Stock by dosage form"><BarList rows={y.dosage_forms} /></Card>
            <Card title="Top manufacturers"><BarList rows={y.top_manufacturers} /></Card>
            <Card title="Quick links">
              <div className="grid gap-2 text-sm">
                <Link to="/qr" className="flex items-center gap-2 rounded-lg border border-gray-200 p-3 hover:bg-gray-50"><QrCode size={18} />Print the counter QR poster</Link>
                <Link to="/team" className="flex items-center gap-2 rounded-lg border border-gray-200 p-3 hover:bg-gray-50"><UserPlus size={18} />Give a staff member access</Link>
                <button onClick={() => api.download('/api/v1/inventory/export.csv', 'stock.csv')} className="flex items-center gap-2 rounded-lg border border-gray-200 p-3 text-left hover:bg-gray-50"><Download size={18} />Download current stock (CSV)</button>
                {y.subscription && <p className="pt-1 text-xs text-gray-500">Plan: {y.subscription.plan} ({y.subscription.status}){y.subscription.current_period_end && `, renews ${y.subscription.current_period_end}`}</p>}
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}

// ------------------------------------------------------------------ FSDA checklist
export function ComplianceChecklist() {
  const c = useQuery({ queryKey: ['compliance'], queryFn: () => api.get('/api/v1/pharmacies/me/compliance'), retry: false })
  return (
    <div className="space-y-4">
      <PageHeader title="UP FSDA checklist" subtitle="Each rule from the reported FSDA circular and whether your Dawayein page meets it. Rules marked 'Do it yourself' happen in your shop, not online." />
      {c.error && (c.error as any).status === 404 ? <Card><Empty>The checklist is not available on this server yet.</Empty></Card> : <ErrorBox error={c.error} />}
      {c.data && <Card><RulesChecklist data={c.data} /></Card>}
      <div className="flex flex-wrap gap-2"><Link to="/profile"><Button variant="secondary">Complete profile</Button></Link><Link to="/publish"><Button>Publish weekly stock</Button></Link></div>
    </div>
  )
}

// ------------------------------------------------------------------ stock alerts
export function StockAlerts() {
  const ins = useQuery({ queryKey: ['insights'], queryFn: () => api.get('/api/v1/pharmacies/me/insights') })
  if (!ins.data) return <ErrorBox error={ins.error} />
  const y = ins.data
  const rows = (list: any[]) => list.map((m) => (
    <tr key={m.id}><td className="p-3 font-medium">{m.name} <span className="text-gray-500">{m.strength}</span></td><td className="p-3">{m.manufacturer ?? '—'}</td>
      <td className="p-3 tabular-nums">{m.quantity}</td><td className="p-3 tabular-nums">{m.threshold}</td><td className="p-3"><Badge tone={stockTone(m.status)}>{m.status.replace(/_/g, ' ')}</Badge></td></tr>))
  return (
    <div className="space-y-4">
      <PageHeader title="Stock alerts" subtitle="Medicines to reorder and batches to clear. Update quantities on the Medicines page, then publish." actions={<Link to="/inventory"><Button variant="secondary">Go to medicines</Button></Link>} />
      <Card title={`Expiring or expired batches (${y.expiring.length})`}>
        {y.expiring.length === 0 ? <Empty>No batches expire in the next 90 days.</Empty> : (
          <Table head={['Medicine', 'Batch', 'Expiry', 'Qty in batch']}>
            {y.expiring.map((b: any) => <tr key={b.medicine_id + b.batch_number}><td className="p-3 font-medium">{b.name}</td><td className="p-3 font-mono text-xs">{b.batch_number}</td><td className="p-3"><Badge tone={b.expired ? 'red' : 'amber'}>{b.expired ? `expired ${b.expiry_date}` : b.expiry_date}</Badge></td><td className="p-3 tabular-nums">{b.quantity}</td></tr>)}
          </Table>)}
      </Card>
      <Card title={`Low stock (${y.low_stock_count})`}>
        {y.low_stock.length === 0 ? <Empty>Nothing running low.</Empty> : <Table head={['Medicine', 'Manufacturer', 'Qty', 'Alert at', 'Status']}>{rows(y.low_stock)}</Table>}
        {y.low_stock_count > y.low_stock.length && <p className="mt-2 text-xs text-gray-500">Showing the {y.low_stock.length} lowest.</p>}
      </Card>
      <Card title={`Out of stock (${y.out_of_stock_count})`}>
        {y.out_of_stock.length === 0 ? <Empty>Nothing out of stock.</Empty> : <Table head={['Medicine', 'Manufacturer', 'Qty', 'Alert at', 'Status']}>{rows(y.out_of_stock)}</Table>}
        {y.out_of_stock_count > y.out_of_stock.length && <Link to="/inventory?status=out_of_stock" className="mt-2 inline-block text-sm text-accent">See all {y.out_of_stock_count}</Link>}
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ onboarding
export function Onboard() {
  const nav = useNavigate()
  const qc = useQueryClient()
  const [f, setF] = useState({ name: '', licence_number: '', licence_holder_name: '', address_line: '', locality: '', district: '', pincode: '', phone: '' })
  const m = useMutation({
    mutationFn: () => api.post('/api/v1/pharmacies', { ...f, pincode: f.pincode || undefined }),
    onSuccess: (r) => { auth.setTenant(r.tenant_id); qc.invalidateQueries(); nav('/profile') },
  })
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })
  return (
    <Card title="Register your pharmacy" className="max-w-xl">
      <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        <Field label="Pharmacy name" value={f.name} onChange={set('name')} required />
        <Field label="Drug licence number" value={f.licence_number} onChange={set('licence_number')} required />
        <Field label="Licence holder name" value={f.licence_holder_name} onChange={set('licence_holder_name')} required />
        <Field label="Licensed premises address" value={f.address_line} onChange={set('address_line')} required />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Town / locality" value={f.locality} onChange={set('locality')} />
          <Field label="District" value={f.district} onChange={set('district')} required />
          <Field label="PIN code" value={f.pincode} onChange={set('pincode')} inputMode="numeric" />
          <Field label="Shop phone" value={f.phone} onChange={set('phone')} inputMode="tel" required />
        </div>
        <ErrorBox error={m.error} />
        <Button disabled={m.isPending}>Submit for verification</Button>
      </form>
    </Card>
  )
}

// ------------------------------------------------------------------ inventory
type Item = { id: string; name: string; brand_name: string | null; generic_name: string | null; composition: string | null; strength: string | null; dosage_form: string | null; pack_size: string | null; manufacturer: string | null; mrp: string | null; quantity: number; status: string; status_override: string | null; version: number; nearest_expiry: string | null; barcode: string | null }

export function Inventory() {
  const qc = useQueryClient()
  const [q, setQ] = useState('')
  const [status, setStatus] = useState(() => new URLSearchParams(window.location.search).get('status') ?? '')
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState<Item | 'new' | null>(null)
  const list = useQuery({
    queryKey: ['inventory', q, status, page],
    queryFn: () => api.get(`/api/v1/inventory?page=${page}&page_size=50&q=${encodeURIComponent(q)}${status ? `&status=${status}` : ''}`),
  })
  const del = useMutation({ mutationFn: (id: string) => api.del(`/api/v1/inventory/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ['inventory'] }) })
  const quick = useMutation({
    mutationFn: (v: { it: Item; body: object }) => api.patch(`/api/v1/inventory/${v.it.id}`, { ...v.body, expected_version: v.it.version }),
    onSettled: () => qc.invalidateQueries({ queryKey: ['inventory'] }),
  })
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><h1 className="text-2xl font-bold">Medicines</h1>{list.data && <p className="text-sm text-gray-500">{list.data.total} medicines</p>}</div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => api.download('/api/v1/inventory/export.csv', 'stock.csv')}><Download size={16} />Export CSV</Button>
          <Button onClick={() => setEditing('new')}><Plus size={16} />Add medicine</Button>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <div className="relative min-w-64 flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={16} />
          <input value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} placeholder="Search name, salt or barcode" className="min-h-10 w-full rounded-lg border border-gray-300 pl-9 pr-3" aria-label="Search medicines" />
        </div>
        <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }} className="rounded-lg border border-gray-300 px-2" aria-label="Status">
          <option value="">All</option><option value="available">In stock</option><option value="out_of_stock">Out of stock</option>
        </select>
      </div>
      <ErrorBox error={quick.error ?? list.error} />
      {editing && <MedicineForm item={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
      <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500">
            <tr><th className="p-3">Medicine</th><th className="p-3">Manufacturer</th><th className="p-3">MRP</th><th className="p-3">Qty</th><th className="p-3">Status</th><th className="p-3">Nearest expiry</th><th className="p-3" /></tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {list.data?.items.map((it: Item) => (
              <tr key={it.id}>
                <td className="p-3"><button className="text-left font-semibold hover:underline" onClick={() => setEditing(it)}>{it.name}</button><div className="text-xs text-gray-500">{it.composition ?? it.generic_name}</div></td>
                <td className="p-3">{it.manufacturer}</td>
                <td className="p-3">{it.mrp ? `₹${it.mrp}` : '—'}</td>
                <td className="p-3">
                  <input type="number" min={0} defaultValue={it.quantity} key={it.version} aria-label={`Quantity of ${it.name}`} className="w-20 rounded border border-gray-300 px-2 py-1"
                    onBlur={(e) => Number(e.target.value) !== it.quantity && quick.mutate({ it, body: { quantity: Number(e.target.value) } })} />
                </td>
                <td className="p-3">
                  <select value={it.status_override ?? 'auto'} aria-label={`Availability of ${it.name}`} className="rounded border border-gray-300 px-1 py-1 text-xs"
                    onChange={(e) => quick.mutate({ it, body: e.target.value === 'auto' ? { clear_status_override: true } : { status_override: e.target.value } })}>
                    <option value="auto">Auto (from qty)</option><option value="available">Available</option><option value="low_stock">Low stock</option><option value="out_of_stock">Out of stock</option>
                  </select>
                  <div className="mt-1"><Badge tone={stockTone(it.status)}>{it.status.replace(/_/g, ' ')}</Badge></div>
                </td>
                <td className="p-3">{it.nearest_expiry ?? '—'}</td>
                <td className="p-3 text-right">
                  <button aria-label={`Remove ${it.name}`} className="rounded p-2 text-gray-400 hover:bg-red-50 hover:text-red-600"
                    onClick={() => confirm(`Remove ${it.name}? It will disappear from the public list at the next publication.`) && del.mutate(it.id)}><Trash2 size={16} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {list.data && list.data.total === 0 && <p className="p-6 text-center text-gray-500">No medicines yet. Add one or use bulk upload.</p>}
      </div>
      {list.data && list.data.total > 50 && (
        <div className="flex items-center gap-3 text-sm">
          <Button variant="secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
          <span>Page {page} of {Math.ceil(list.data.total / 50)}</span>
          <Button variant="secondary" disabled={page * 50 >= list.data.total} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      )}
    </div>
  )
}

function MedicineForm({ item, onClose }: { item: Item | null; onClose: () => void }) {
  const qc = useQueryClient()
  const keys = ['name', 'brand_name', 'generic_name', 'composition', 'strength', 'dosage_form', 'pack_size', 'manufacturer', 'mrp', 'barcode'] as const
  const [f, setF] = useState<Record<string, string>>(() => Object.fromEntries(keys.map((k) => [k, (item?.[k] as string) ?? ''])))
  const [qty, setQty] = useState(String(item?.quantity ?? 0))
  const [thr, setThr] = useState(String((item as any)?.low_stock_threshold ?? 5))
  const m = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = Object.fromEntries(keys.map((k) => [k, f[k] === '' ? null : f[k]]))
      body.quantity = Number(qty)
      body.low_stock_threshold = Number(thr)
      return item ? api.patch(`/api/v1/inventory/${item.id}`, { ...body, expected_version: item.version }) : api.post('/api/v1/inventory', body)
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['inventory'] }); onClose() },
  })
  const label: Record<string, string> = { name: 'Medicine name *', brand_name: 'Brand', generic_name: 'Generic name', composition: 'Composition', strength: 'Strength', dosage_form: 'Dosage form', pack_size: 'Pack size', manufacturer: 'Manufacturer', mrp: 'MRP (₹)', barcode: 'Barcode' }
  return (
    <Card title={item ? `Edit ${item.name}` : 'Add medicine'} actions={<Button variant="ghost" onClick={onClose}>Close</Button>}>
      <form className="grid gap-3 sm:grid-cols-3" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        {keys.map((k) => <Field key={k} label={label[k]} value={f[k]} required={k === 'name'} onChange={(e) => setF({ ...f, [k]: e.target.value })} />)}
        <Field label="Quantity" type="number" min={0} value={qty} onChange={(e) => setQty(e.target.value)} hint={item ? 'Set by batches when batches exist' : undefined} />
        <Field label="Low-stock alert at" type="number" min={0} value={thr} onChange={(e) => setThr(e.target.value)} />
        <div className="sm:col-span-3"><ErrorBox error={m.error} /></div>
        <div className="sm:col-span-3"><Button disabled={m.isPending}>Save</Button></div>
      </form>
      {item && <Batches medicineId={item.id} />}
    </Card>
  )
}

function Batches({ medicineId }: { medicineId: string }) {
  const qc = useQueryClient()
  const b = useQuery({ queryKey: ['batches', medicineId], queryFn: () => api.get(`/api/v1/inventory/${medicineId}/batches`), retry: false })
  const [f, setF] = useState({ batch_number: '', expiry_date: '', quantity: '', purchase_price: '', supplier_name: '' })
  const save = useMutation({
    mutationFn: () => api.put(`/api/v1/inventory/${medicineId}/batches`, { batch_number: f.batch_number, expiry_date: f.expiry_date || null, quantity: Number(f.quantity || 0), purchase_price: f.purchase_price || null, supplier_name: f.supplier_name || null }),
    onSuccess: () => { setF({ batch_number: '', expiry_date: '', quantity: '', purchase_price: '', supplier_name: '' }); qc.invalidateQueries({ queryKey: ['batches', medicineId] }); qc.invalidateQueries({ queryKey: ['inventory'] }) },
  })
  if (b.error && (b.error as any).status === 403) return null // staff cannot see private batch data
  return (
    <div className="mt-6 border-t border-gray-100 pt-4">
      <h3 className="mb-2 font-semibold">Batches <span className="text-xs font-normal text-gray-500">(private: purchase price and supplier never go public)</span></h3>
      {b.data?.length ? (
        <table className="mb-3 w-full text-sm"><thead className="text-left text-xs uppercase text-gray-500"><tr><th className="p-2">Batch</th><th className="p-2">Expiry</th><th className="p-2">Qty</th><th className="p-2">Cost</th><th className="p-2">Supplier</th></tr></thead>
          <tbody>{b.data.map((x: any) => <tr key={x.id} className="border-t border-gray-100"><td className="p-2 font-mono text-xs">{x.batch_number}</td><td className="p-2">{x.expiry_date ?? '—'}</td><td className="p-2">{x.quantity}</td><td className="p-2">{x.purchase_price ? `₹${x.purchase_price}` : '—'}</td><td className="p-2">{x.supplier_name ?? '—'}</td></tr>)}</tbody></table>
      ) : <p className="mb-3 text-sm text-gray-500">No batches. Adding a batch makes quantity the sum of its batches.</p>}
      <form className="grid gap-2 sm:grid-cols-6" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <Field label="Batch no." value={f.batch_number} onChange={(e) => setF({ ...f, batch_number: e.target.value })} required />
        <Field label="Expiry" type="date" value={f.expiry_date} onChange={(e) => setF({ ...f, expiry_date: e.target.value })} />
        <Field label="Qty" type="number" min={0} value={f.quantity} onChange={(e) => setF({ ...f, quantity: e.target.value })} required />
        <Field label="Cost (₹)" inputMode="decimal" value={f.purchase_price} onChange={(e) => setF({ ...f, purchase_price: e.target.value })} />
        <Field label="Supplier" value={f.supplier_name} onChange={(e) => setF({ ...f, supplier_name: e.target.value })} />
        <div className="self-end"><Button variant="secondary" disabled={save.isPending}>Add / update</Button></div>
      </form>
      <ErrorBox error={save.error} />
    </div>
  )
}

// ------------------------------------------------------------------ bulk import
export function Imports() {
  const qc = useQueryClient()
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<any>(null)
  const [mapping, setMapping] = useState<Record<string, number> | null>(null)
  const history = useQuery({ queryKey: ['imports'], queryFn: () => api.get('/api/v1/inventory/imports') })
  const upload = useMutation({
    mutationFn: (mp?: Record<string, number>) => {
      const fd = new FormData()
      fd.append('file', file!)
      if (mp) fd.append('mapping', JSON.stringify(mp))
      return api.post('/api/v1/inventory/import', fd)
    },
    onSuccess: (r) => { setResult(r); setMapping(r.column_mapping.mapping); qc.invalidateQueries({ queryKey: ['imports'] }) },
  })
  const confirm = useMutation({
    mutationFn: () => api.post(`/api/v1/inventory/imports/${result.id}/confirm`),
    onSuccess: (r) => { setResult({ ...result, status: 'applied', applied: r }); qc.invalidateQueries() },
  })
  const header: string[] = result?.column_mapping?.header ?? []
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Bulk stock upload</h1>
        <Button variant="secondary" onClick={() => api.download('/api/v1/inventory/import/template.csv', 'dawayein-stock-template.csv')}><Download size={16} />CSV template</Button>
      </div>
      <Card title="1. Choose a CSV or Excel file">
        <div className="flex flex-wrap items-center gap-3">
          <input type="file" accept=".csv,.xlsx" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null) }} aria-label="Stock file" />
          <Button disabled={!file || upload.isPending} onClick={() => upload.mutate(undefined)}>Check file</Button>
        </div>
        <p className="mt-2 text-xs text-gray-500">Nothing changes until you confirm in step 3. Purchase price and supplier stay private.</p>
        <div className="mt-3"><ErrorBox error={upload.error} /></div>
      </Card>
      {result && (
        <>
          <Card title="2. Check column mapping and errors">
            <div className="grid gap-2 sm:grid-cols-3">
              {result.fields.map((fld: string) => (
                <label key={fld} className="flex items-center justify-between gap-2 text-sm">
                  <span className="text-gray-600">{fld}</span>
                  <select className="w-40 rounded border border-gray-300 p-1" value={mapping?.[fld] ?? ''}
                    onChange={(e) => { const m = { ...mapping }; e.target.value === '' ? delete m[fld] : (m[fld] = Number(e.target.value)); setMapping(m) }}>
                    <option value="">— not in file —</option>
                    {header.map((h, i) => <option key={i} value={i}>{h}</option>)}
                  </select>
                </label>
              ))}
            </div>
            {result.status === 'validated' || result.status === 'failed' ? (
              <Button variant="secondary" className="mt-3" onClick={() => upload.mutate(mapping ?? undefined)}>Re-check with this mapping</Button>
            ) : null}
            <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-5">
              <Stat label="Rows" value={result.total_rows} /><Stat label="Valid" value={result.valid_rows} tone="green" />
              <Stat label="Errors" value={result.error_rows} tone="red" /><Stat label="New medicines" value={result.to_create} tone="blue" />
              <Stat label="Updates" value={result.to_update} tone="amber" />
            </div>
            {result.errors.length > 0 && (
              <div className="mt-4 max-h-60 overflow-auto rounded border border-red-100">
                <table className="w-full text-sm"><tbody>
                  {result.errors.map((e: any, i: number) => (
                    <tr key={i} className="border-b border-red-50"><td className="p-2 text-gray-500">Row {e.row_number}</td><td className="p-2">{e.field}</td><td className="p-2">{e.message}</td><td className="p-2"><Badge tone={e.severity === 'error' ? 'red' : 'amber'}>{e.severity}</Badge></td></tr>
                  ))}
                </tbody></table>
              </div>
            )}
          </Card>
          <Card title="3. Preview and confirm">
            <div className="max-h-72 overflow-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs uppercase text-gray-500"><tr><th className="p-2">Row</th><th className="p-2">Medicine</th><th className="p-2">Qty</th><th className="p-2">MRP</th><th className="p-2">Action</th></tr></thead>
                <tbody>{result.preview.map((r: any) => (
                  <tr key={r.row_number} className={r.valid ? '' : 'bg-red-50 text-gray-400 line-through'}>
                    <td className="p-2">{r.row_number}</td><td className="p-2">{r.name} {r.strength}</td><td className="p-2">{r.quantity ?? '—'}</td><td className="p-2">{r.mrp ?? '—'}</td>
                    <td className="p-2">{r.valid ? <Badge tone={r.action === 'create' ? 'blue' : 'amber'}>{r.action}</Badge> : 'skipped'}</td>
                  </tr>))}
                </tbody>
              </table>
            </div>
            <ErrorBox error={confirm.error} />
            {result.status === 'validated' && <Button className="mt-3" disabled={confirm.isPending} onClick={() => confirm.mutate()}>Save {result.valid_rows} valid rows to inventory</Button>}
            {result.status === 'applied' && <p className="mt-3 text-sm text-emerald-700">Saved. <Link to="/publish" className="font-semibold underline">Publish the stock list</Link> to update the public page.</p>}
          </Card>
        </>
      )}
      <Card title="Import history">
        <table className="w-full text-sm"><tbody>
          {history.data?.map((h: any) => <tr key={h.id} className="border-b border-gray-100"><td className="p-2">{fmt(h.created_at)}</td><td className="p-2">{h.filename}</td><td className="p-2">{h.valid_rows}/{h.total_rows} valid</td><td className="p-2"><Badge tone={h.status === 'applied' ? 'green' : h.status === 'failed' ? 'red' : 'gray'}>{h.status}</Badge></td></tr>)}
        </tbody></table>
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ publishing
export function PublishPage() {
  const qc = useQueryClient()
  const [ack, setAck] = useState(false)
  const idem = useMemo(() => crypto.randomUUID(), [])
  const pv = useQuery({ queryKey: ['preview'], queryFn: () => api.post('/api/v1/stock-publications/preview'), refetchOnWindowFocus: false })
  const pub = useMutation({
    mutationFn: () => api.post('/api/v1/stock-publications', {
      idempotency_key: idem, confirm: true, confirmation_text: pv.data.confirmation_text,
      expected_content_hash: pv.data.content_hash, client_platform: 'web',
    }),
    onSuccess: () => qc.invalidateQueries(),
  })
  if (!pv.data) return <ErrorBox error={pv.error} />
  const d = pv.data
  if (pub.data) return (
    <Card title="Published">
      <p className="flex items-center gap-2 text-emerald-700"><CheckCircle2 /> Version {pub.data.publication.version} is live with {pub.data.publication.item_count} medicines.</p>
      <Link to="/" className="mt-3 inline-block text-accent underline">Back to dashboard</Link>
    </Card>
  )
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Publish weekly stock</h1>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Medicines" value={d.item_count} /><Stat label="Available" value={d.available_count} tone="green" />
        <Stat label="Out of stock" value={d.out_of_stock_count} tone="red" /><Stat label="Newly added" value={d.changes_since_last.added} tone="blue" />
        <Stat label="Status changed" value={d.changes_since_last.availability_changed} tone="amber" />
      </div>
      {d.issues.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm">
          <p className="font-semibold">Before publishing</p>
          <ul className="mt-1 list-disc pl-5">{d.issues.map((i: any) => <li key={i.code}>{i.message}{!i.blocking && ' (recommended)'}</li>)}</ul>
          <Link to="/profile" className="mt-2 inline-block font-semibold text-accent underline">Complete profile</Link>
        </div>
      )}
      <Card title="This is what the public will see">
        <div className="max-h-96 overflow-auto">
          <table className="w-full text-sm"><tbody>
            {d.items.map((i: any) => <tr key={i.medicine_id} className="border-b border-gray-100"><td className="p-2 font-medium">{i.name}</td><td className="p-2 text-gray-500">{i.manufacturer}</td><td className="p-2">{i.mrp ? `₹${i.mrp}` : ''}</td><td className="p-2"><Badge tone={stockTone(i.availability)}>{i.availability.replace(/_/g, ' ')}</Badge></td></tr>)}
          </tbody></table>
        </div>
      </Card>
      <Card>
        <label className="flex items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1 h-5 w-5" checked={ack} onChange={(e) => setAck(e.target.checked)} />
          <span>{d.confirmation_text}</span>
        </label>
        <ErrorBox error={pub.error} />
        <div className="mt-3 flex gap-2">
          <Button className="min-h-12 px-6" disabled={!ack || !d.can_publish || pub.isPending} onClick={() => pub.mutate()}>Confirm and publish</Button>
          <Button variant="secondary" onClick={() => pv.refetch()}>Refresh preview</Button>
        </div>
      </Card>
    </div>
  )
}

export function PublishHistory() {
  const h = useQuery({ queryKey: ['history'], queryFn: () => api.get('/api/v1/stock-publications/history?page_size=100') })
  return (
    <div className="space-y-4">
      <PageHeader title="Publication history" subtitle="A permanent record of every stock list you published. Open a version to see exactly what the public saw." />
      <Table head={['Version', 'Published', 'By', 'Items', 'Available', 'From', 'Fingerprint']} empty={h.data?.total === 0 && <Empty>You have not published yet. <Link className="text-accent underline" to="/publish">Publish now</Link></Empty>}>
        {h.data?.items.map((p: any) => (
          <tr key={p.id}><td className="p-3"><Link className="font-semibold text-accent" to={`/history/${p.id}`}>v{p.version}</Link></td><td className="p-3">{fmt(p.published_at)}</td><td className="p-3">{p.published_by_name}</td><td className="p-3 tabular-nums">{p.item_count}</td><td className="p-3 tabular-nums">{p.available_count}</td><td className="p-3">{p.client_platform}</td><td className="p-3 font-mono text-xs">{p.content_hash.slice(0, 12)}</td></tr>
        ))}
      </Table>
    </div>
  )
}

export function PublicationDetail() {
  const { id } = useParams()
  const [q, setQ] = useState('')
  const p = useQuery({ queryKey: ['publication', id], queryFn: () => api.get(`/api/v1/stock-publications/${id}`) })
  if (!p.data) return <ErrorBox error={p.error} />
  const d = p.data
  const items = d.items.filter((i: any) => !q || i.name.toLowerCase().includes(q.toLowerCase()))
  return (
    <div className="space-y-4">
      <Link to="/history" className="text-sm text-accent">← All versions</Link>
      <PageHeader title={`Version ${d.version}`} subtitle={`Published ${fmt(d.published_at)} by ${d.published_by_name ?? '—'} from ${d.client_platform ?? '—'} · ${d.available_count} of ${d.item_count} available`}
        actions={<Button variant="secondary" onClick={() => api.download(`/api/v1/stock-publications/${id}/export.csv`, `stock-v${d.version}.csv`)}><Download size={16} />CSV</Button>} />
      <Card title="Owner confirmation"><p className="text-sm text-gray-700">{d.owner_confirmation}</p><p className="mt-2 font-mono text-xs text-gray-500">Fingerprint {d.content_hash} · rules v{d.regulatory_config_version}</p></Card>
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search this list" className="min-h-10 w-full rounded-lg border border-gray-300 px-3" aria-label="Search" />
      <Table head={['Medicine', 'Form', 'Pack', 'Manufacturer', 'Availability']}>
        {items.map((i: any, n: number) => <tr key={n}><td className="p-3 font-medium">{i.name} <span className="text-gray-500">{i.strength}</span></td><td className="p-3">{i.dosage_form}</td><td className="p-3">{i.pack_size}</td><td className="p-3">{i.manufacturer}</td><td className="p-3"><Badge tone={stockTone(i.availability)}>{i.availability.replace(/_/g, ' ')}</Badge></td></tr>)}
      </Table>
    </div>
  )
}

// ------------------------------------------------------------------ team & activity
export function Team() {
  const qc = useQueryClient()
  const t = useQuery({ queryKey: ['team'], queryFn: () => api.get('/api/v1/pharmacies/me/team') })
  const [f, setF] = useState({ mobile: '', full_name: '', password: '', role: 'staff' })
  const add = useMutation({ mutationFn: () => api.post('/api/v1/pharmacies/me/team', { ...f, password: f.password || undefined }), onSuccess: () => { setF({ mobile: '', full_name: '', password: '', role: 'staff' }); qc.invalidateQueries({ queryKey: ['team'] }) } })
  const del = useMutation({ mutationFn: (uid: string) => api.del(`/api/v1/pharmacies/me/team/${uid}`), onSuccess: () => qc.invalidateQueries({ queryKey: ['team'] }) })
  return (
    <div className="space-y-4">
      <PageHeader title="Team" subtitle="Staff can add and edit medicines and upload stock files. Only owners can publish the weekly stock list, change the profile or manage the team." />
      <ErrorBox error={del.error} />
      <Table head={['Name', 'Mobile', 'Role', 'Last active', '']}>
        {t.data?.map((u: any) => (
          <tr key={u.user_id}><td className="p-3 font-medium">{u.full_name ?? '—'}{u.user_id === auth.user?.id && <span className="text-gray-500"> (you)</span>}</td><td className="p-3 font-mono text-xs">{u.mobile}</td>
            <td className="p-3"><Badge tone={u.role === 'owner' ? 'blue' : 'gray'}>{u.role}</Badge></td><td className="p-3">{fmt(u.last_seen_at)}</td>
            <td className="p-3 text-right">{u.user_id !== auth.user?.id && <Button variant="ghost" onClick={() => confirm(`Remove ${u.full_name ?? u.mobile}? They lose access to this pharmacy straight away.`) && del.mutate(u.user_id)}>Remove</Button>}</td></tr>))}
      </Table>
      <Card title="Add a person" className="max-w-2xl">
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); add.mutate() }}>
          <Field label="Mobile number" inputMode="tel" value={f.mobile} onChange={(e) => setF({ ...f, mobile: e.target.value })} required />
          <Field label="Full name" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} required />
          <Field label="Starting password" type="password" autoComplete="new-password" minLength={8} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} hint="Needed only if they don't have a Dawayein login yet. Ask them to change it after first login." />
          <label className="block text-sm"><span className="mb-1 block font-medium text-gray-700">Role</span>
            <select className="min-h-10 w-full rounded-lg border border-gray-300 px-2" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="staff">Staff</option><option value="owner">Co-owner</option></select></label>
          <div className="sm:col-span-2"><ErrorBox error={add.error} /></div>
          <div><Button disabled={add.isPending}><UserPlus size={16} />Give access</Button></div>
        </form>
      </Card>
    </div>
  )
}

export function Activity() {
  const [offset, setOffset] = useState(0)
  const a = useQuery({ queryKey: ['activity', offset], queryFn: () => api.get(`/api/v1/pharmacies/me/activity?limit=100&offset=${offset}`) })
  return (
    <div className="space-y-4">
      <PageHeader title="Activity log" subtitle="Who changed what in your pharmacy account. Kept for inspection." />
      <ErrorBox error={a.error} />
      <Table head={['When', 'What', 'Who', 'Details']} empty={a.data?.length === 0 && <Empty>No activity yet.</Empty>}>
        {a.data?.map((r: any, i: number) => (
          <tr key={i}><td className="whitespace-nowrap p-3">{fmt(r.created_at)}</td><td className="p-3">{actionLabel(r.action)}</td><td className="p-3">{r.actor ?? 'system'}</td>
            <td className="max-w-sm truncate p-3 text-xs text-gray-500" title={JSON.stringify(r.detail)}>{r.detail?.fields ? `Fields: ${r.detail.fields.join(', ')}` : Object.keys(r.detail ?? {}).length ? JSON.stringify(r.detail) : ''}</td></tr>))}
      </Table>
      <div className="flex gap-2"><Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 100))}>Newer</Button><Button variant="secondary" disabled={(a.data?.length ?? 0) < 100} onClick={() => setOffset(offset + 100)}>Older</Button></div>
    </div>
  )
}

// ------------------------------------------------------------------ profile
export function Profile() {
  const qc = useQueryClient()
  const p = useQuery({ queryKey: ['pharmacy'], queryFn: () => api.get('/api/v1/pharmacies/me') })
  const reg = useQuery({ queryKey: ['regcfg'], queryFn: () => api.get('/api/v1/public/regulatory-config') })
  const [f, setF] = useState<Record<string, string> | null>(null)
  const [ph, setPh] = useState({ full_name: '', registration_number: '', qualification: '' })
  const save = useMutation({ mutationFn: (b: object) => api.patch('/api/v1/pharmacies/me', b), onSuccess: () => qc.invalidateQueries({ queryKey: ['pharmacy'] }) })
  const addPh = useMutation({ mutationFn: () => api.post('/api/v1/pharmacies/me/pharmacists', ph), onSuccess: () => qc.invalidateQueries({ queryKey: ['pharmacy'] }) })
  const upload = useMutation({
    mutationFn: ({ kind, file, pharmacist_id }: { kind: string; file: File; pharmacist_id?: string }) => {
      const fd = new FormData(); fd.append('kind', kind); fd.append('file', file); if (pharmacist_id) fd.append('pharmacist_id', pharmacist_id)
      return api.post('/api/v1/pharmacies/me/documents', fd)
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['pharmacy'] }),
  })
  if (!p.data) return <ErrorBox error={p.error} />
  const d = p.data
  const fields = ['name', 'licence_holder_name', 'licence_holder_address', 'address_line', 'locality', 'district', 'pincode', 'phone', 'whatsapp', 'email', 'gstin']
  const form = f ?? Object.fromEntries(fields.map((k) => [k, d[k] ?? '']))
  const cls = (k: string) => reg.data?.config.pharmacy_fields[k]
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Pharmacy profile</h1>
      <p className="text-sm text-gray-600">Fields marked <Badge tone="red">reported mandatory</Badge> are listed in news reports of UP FSDA circular FSDA/OC/2026-27/3208. They have not been checked against the original order. Changing name, address or licence holder sends your profile for re-verification.</p>
      <Card title={<>Business details <Badge tone={d.profile_verification === 'verified' ? 'green' : 'gray'}>{d.profile_verification}</Badge></>}>
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v === '' ? null : v]))) }}>
          {fields.map((k) => (
            <Field key={k} label={k.replace(/_/g, ' ') + (cls(k) === 'reported_mandatory' ? ' *' : '')} value={form[k]} onChange={(e) => setF({ ...form, [k]: e.target.value })} />
          ))}
          <div className="sm:col-span-2"><ErrorBox error={save.error} /></div>
          <div><Button disabled={save.isPending}>Save</Button></div>
        </form>
      </Card>
      <Card title="Drug licence">
        {d.licences.map((l: any) => <p key={l.id} className="text-sm">No. <strong className="font-mono">{l.licence_number}</strong> · form {l.licence_form ?? '—'} · valid until {l.valid_until ?? '—'} · <Badge tone={l.verification_status === 'verified' ? 'green' : 'gray'}>{l.verification_status}</Badge></p>)}
        <LicenceForm current={d.licences[0]} />
        <label className="mt-3 block text-sm">Upload licence copy (PDF/JPG, private): <input type="file" accept="application/pdf,image/*" onChange={(e) => e.target.files?.[0] && upload.mutate({ kind: 'licence', file: e.target.files[0] })} /></label>
      </Card>
      <Card title="Registered pharmacist">
        {d.pharmacists.map((x: any) => (
          <div key={x.id} className="mb-3 flex flex-wrap items-center gap-3 text-sm">
            <strong>{x.full_name}</strong><span className="font-mono">{x.registration_number}</span><span>{x.pharmacy_council}</span>
            <Badge tone={x.verification_status === 'verified' ? 'green' : 'gray'}>{x.verification_status}</Badge>
            {!x.photo_document_id && <Badge tone="amber">photo missing</Badge>}
            <label>Photo: <input type="file" accept="image/*" onChange={(e) => e.target.files?.[0] && upload.mutate({ kind: 'pharmacist_photo', file: e.target.files[0], pharmacist_id: x.id })} /></label>
          </div>
        ))}
        <form className="mt-2 grid gap-2 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); addPh.mutate() }}>
          <Field label="Pharmacist name" value={ph.full_name} onChange={(e) => setPh({ ...ph, full_name: e.target.value })} required />
          <Field label="Registration no." value={ph.registration_number} onChange={(e) => setPh({ ...ph, registration_number: e.target.value })} required />
          <Field label="Qualification" value={ph.qualification} onChange={(e) => setPh({ ...ph, qualification: e.target.value })} />
          <div className="self-end"><Button disabled={addPh.isPending}>{d.pharmacists.length ? 'Replace primary' : 'Add'}</Button></div>
        </form>
        <ErrorBox error={addPh.error ?? upload.error} />
      </Card>
      <HoursCard hours={d.business_hours} />
      <Card title="Logo">
        <input type="file" accept="image/*" aria-label="Logo" onChange={(e) => e.target.files?.[0] && upload.mutate({ kind: 'logo', file: e.target.files[0] })} />
      </Card>
    </div>
  )
}

function LicenceForm({ current }: { current?: any }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ licence_number: current?.licence_number ?? '', licence_form: current?.licence_form ?? '', issuing_authority: current?.issuing_authority ?? '', valid_from: current?.valid_from ?? '', valid_until: current?.valid_until ?? '' })
  const m = useMutation({
    mutationFn: () => api.put('/api/v1/pharmacies/me/licence', Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v === '' ? null : v]))),
    onSuccess: () => { setOpen(false); qc.invalidateQueries({ queryKey: ['pharmacy'] }) },
  })
  if (!open) return <Button variant="ghost" className="mt-2 px-0" onClick={() => setOpen(true)}>Edit licence details</Button>
  return (
    <form className="mt-3 grid gap-3 sm:grid-cols-3" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
      <Field label="Licence number *" value={f.licence_number} onChange={(e) => setF({ ...f, licence_number: e.target.value })} required />
      <Field label="Form (e.g. 20/21)" value={f.licence_form} onChange={(e) => setF({ ...f, licence_form: e.target.value })} />
      <Field label="Issuing authority" value={f.issuing_authority} onChange={(e) => setF({ ...f, issuing_authority: e.target.value })} />
      <Field label="Valid from" type="date" value={f.valid_from} onChange={(e) => setF({ ...f, valid_from: e.target.value })} />
      <Field label="Valid until" type="date" value={f.valid_until} onChange={(e) => setF({ ...f, valid_until: e.target.value })} />
      <div className="sm:col-span-3 text-xs text-gray-500">Saving sends the licence for re-verification.</div>
      <div className="sm:col-span-3"><ErrorBox error={m.error} /></div>
      <div className="flex gap-2"><Button disabled={m.isPending}>Save licence</Button><Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button></div>
    </form>
  )
}

const DAYS = [['mon', 'Monday'], ['tue', 'Tuesday'], ['wed', 'Wednesday'], ['thu', 'Thursday'], ['fri', 'Friday'], ['sat', 'Saturday'], ['sun', 'Sunday']] as const

function HoursCard({ hours }: { hours: Record<string, string> | null }) {
  const qc = useQueryClient()
  const [h, setH] = useState<Record<string, string>>(() => ({ ...Object.fromEntries(DAYS.map(([k]) => [k, ''])), ...(hours ?? {}) }))
  const m = useMutation({ mutationFn: () => api.patch('/api/v1/pharmacies/me', { business_hours: Object.fromEntries(Object.entries(h).filter(([, v]) => v.trim())) }), onSuccess: () => qc.invalidateQueries({ queryKey: ['pharmacy'] }) })
  return (
    <Card title="Opening hours" actions={<Button variant="ghost" onClick={() => setH(Object.fromEntries(DAYS.map(([k]) => [k, k === 'sun' ? '' : '09:00-21:00'])))}>Fill 9 to 9, Sunday closed</Button>}>
      <form className="grid gap-2 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        {DAYS.map(([k, l]) => <Field key={k} label={l} placeholder="Closed, or e.g. 09:00-21:00" value={h[k] ?? ''} onChange={(e) => setH({ ...h, [k]: e.target.value })} />)}
        <div className="sm:col-span-2"><ErrorBox error={m.error} /></div>
        <div><Button disabled={m.isPending}>Save hours</Button>{m.isSuccess && <span className="ml-2 text-sm text-emerald-700">Saved.</span>}</div>
      </form>
    </Card>
  )
}

// ------------------------------------------------------------------ QR
export function QrPage() {
  const p = useQuery({ queryKey: ['pharmacy'], queryFn: () => api.get('/api/v1/pharmacies/me') })
  const png = useQuery({ queryKey: ['qrpng'], queryFn: async () => URL.createObjectURL(await request<Blob>('GET', '/api/v1/pharmacies/me/qr.png', undefined, true)) })
  if (!p.data) return null
  const share = `https://wa.me/?text=${encodeURIComponent(`${p.data.name}: see our licence, pharmacist and medicine stock at ${p.data.public_url}`)}`
  return (
    <Card title="Permanent QR code" className="max-w-xl">
      <p className="text-sm text-gray-600">This QR code always opens <strong>{p.data.public_url}</strong>. It does not change when you update stock, so print it once and keep it at the billing counter.</p>
      {png.data && <img src={png.data} alt="QR code for the pharmacy page" className="mx-auto my-4 w-56" />}
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => api.download('/api/v1/pharmacies/me/qr.png', `${p.data.slug}-qr.png`)}>PNG</Button>
        <Button variant="secondary" onClick={() => api.download('/api/v1/pharmacies/me/qr.svg', `${p.data.slug}-qr.svg`)}>SVG</Button>
        <Button onClick={() => api.download('/api/v1/pharmacies/me/qr-poster.pdf', `${p.data.slug}-poster.pdf`)}>Printable poster (PDF)</Button>
        <a href={share} target="_blank" rel="noreferrer"><Button variant="secondary">Share on WhatsApp</Button></a>
      </div>
    </Card>
  )
}

// ------------------------------------------------------------------ notifications & account
export function Notifications() {
  const qc = useQueryClient()
  const n = useQuery({ queryKey: ['notifications'], queryFn: () => api.get('/api/v1/pharmacies/me/notifications') })
  const prefs = useQuery({ queryKey: ['prefs'], queryFn: () => api.get('/api/v1/pharmacies/me/notification-preferences') })
  const save = useMutation({ mutationFn: (p: object) => api.put('/api/v1/pharmacies/me/notification-preferences', p), onSuccess: () => qc.invalidateQueries({ queryKey: ['prefs'] }) })
  const readAll = useMutation({ mutationFn: () => api.post('/api/v1/pharmacies/me/notifications/read-all'), onSuccess: () => qc.invalidateQueries() })
  const LABEL: Record<string, string> = { stock_due: 'Weekly update due', stock_overdue: 'Overdue updates', import_failed: 'Failed imports', verification: 'Verification status', doc_expiry: 'Document expiry' }
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card title="Notifications" className="lg:col-span-2" actions={n.data?.some((x: any) => !x.read) && <Button variant="ghost" onClick={() => readAll.mutate()}>Mark all read</Button>}>
        {n.data?.length === 0 && <p className="text-sm text-gray-500">No notifications.</p>}
        <ul className="divide-y divide-gray-100">{n.data?.map((x: any) => <li key={x.id} className="flex gap-2 py-2 text-sm">{!x.read && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-accent" aria-label="unread" />}<div><p className={x.read ? '' : 'font-semibold'}>{x.title} {x.kind === 'announcement' && <Badge tone="blue">from Dawayein</Badge>}</p><p className="text-gray-600">{x.body}</p><p className="text-xs text-gray-400">{fmt(x.created_at)}</p></div></li>)}</ul>
      </Card>
      <Card title="Preferences">
        {prefs.data && Object.keys(LABEL).map((k) => (
          <label key={k} className="flex items-center justify-between py-1.5 text-sm">{LABEL[k]}
            <input type="checkbox" className="h-5 w-5" checked={!!prefs.data[k]} onChange={(e) => save.mutate({ [k]: e.target.checked })} />
          </label>
        ))}
        <p className="mt-2 text-xs text-gray-500">Reminders never count as a stock update. Only a confirmed publication does.</p>
      </Card>
    </div>
  )
}

export function AccountSettings() {
  const qc = useQueryClient()
  const nav = useNavigate()
  const s = useQuery({ queryKey: ['sessions'], queryFn: () => api.get('/api/v1/auth/sessions') })
  const revoke = useMutation({ mutationFn: (id: string) => api.del(`/api/v1/auth/sessions/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ['sessions'] }) })
  const [pin, setPin] = useState('')
  const setPinM = useMutation({ mutationFn: () => api.post('/api/v1/auth/pin', { pin }) })
  const [pw, setPw] = useState({ current_password: '', new_password: '' })
  const pwM = useMutation({ mutationFn: () => api.post('/api/v1/auth/password', pw), onSuccess: () => setPw({ current_password: '', new_password: '' }) })
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Logged-in devices" actions={<Button variant="danger" onClick={async () => { await api.post('/api/v1/auth/logout-all'); auth.set(null); nav('/login') }}>Log out all devices</Button>}>
        <ul className="divide-y divide-gray-100 text-sm">{s.data?.map((x: any) => (
          <li key={x.id} className="flex items-center justify-between py-2">
            <span>{x.platform ?? 'device'} · {x.device_name?.slice(0, 40) ?? ''} <span className="text-gray-400">· last used {fmt(x.last_used_at)}</span> {x.current && <Badge tone="green">this device</Badge>}</span>
            {!x.current && <Button variant="ghost" onClick={() => revoke.mutate(x.id)}>Log out</Button>}
          </li>))}
        </ul>
      </Card>
      <Card title="Password">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); pwM.mutate() }}>
          <Field label="Current password (leave empty if you never set one)" type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
          <Field label="New password" type="password" autoComplete="new-password" minLength={8} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required />
          <Button disabled={pwM.isPending}>Change password</Button>
        </form>
        {pwM.isSuccess && <p className="mt-2 text-sm text-emerald-700">Password changed.</p>}
        <ErrorBox error={pwM.error} />
      </Card>
      <Card title="App PIN">
        <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); setPinM.mutate() }}>
          <Field label="4–6 digit PIN for quick login on the Android app" type="password" inputMode="numeric" value={pin} onChange={(e) => setPin(e.target.value)} />
          <Button disabled={setPinM.isPending}>Set PIN</Button>
        </form>
        {setPinM.isSuccess && <p className="mt-2 text-sm text-emerald-700">PIN saved.</p>}
        <ErrorBox error={setPinM.error} />
      </Card>
    </div>
  )
}

export { freshTone }
