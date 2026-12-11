import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { api, fmt } from '../api'
import { Badge, Button, Card, ErrorBox, Stat, freshTone } from '../ui'

const STATUS_TONE: Record<string, 'green' | 'amber' | 'red' | 'gray'> = { active: 'green', pending_verification: 'amber', rejected: 'red', suspended: 'red' }

export function AdminOverview() {
  const m = useQuery({ queryKey: ['admin-metrics'], queryFn: () => api.get('/api/v1/admin/metrics'), refetchInterval: 30_000 })
  if (!m.data) return <ErrorBox error={m.error} />
  const x = m.data
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Platform overview</h1>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Registered pharmacies" value={x.total_pharmacies} />
        <Stat label="Active" value={x.active_pharmacies} tone="green" />
        <Link to="/admin/tenants?status=pending_verification"><Stat label="Pending verification" value={x.pending_verification} tone="amber" /></Link>
        <Link to="/admin/compliance?flag=stock_not_published"><Stat label="Overdue stock updates" value={x.overdue_stock_updates} tone="red" /></Link>
        <Stat label="Medicine records" value={x.total_medicine_records} />
        <Stat label="Stock publications" value={x.successful_publications} tone="blue" />
        <Stat label="Failed imports" value={x.failed_imports} tone="red" />
        <Stat label="API / jobs" value={<span className="text-base">{x.api_health} / {x.job_health.status}</span>} tone={x.job_health.status === 'ok' ? 'green' : 'amber'} />
      </div>
    </div>
  )
}

export function AdminTenants() {
  const params = new URLSearchParams(window.location.search)
  const [q, setQ] = useState('')
  const [status, setStatus] = useState(params.get('status') ?? '')
  const [from, setFrom] = useState('')
  const t = useQuery({
    queryKey: ['admin-tenants', q, status, from],
    queryFn: () => api.get(`/api/v1/admin/tenants?page_size=100&q=${encodeURIComponent(q)}${status ? `&status=${status}` : ''}${from ? `&registered_from=${from}` : ''}`),
  })
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Pharmacies</h1>
      <div className="flex flex-wrap gap-2">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, licence no., town or district" className="min-h-10 min-w-72 flex-1 rounded-lg border border-gray-300 px-3" aria-label="Search" />
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="rounded-lg border border-gray-300 px-2" aria-label="Status">
          <option value="">All statuses</option><option value="pending_verification">Pending</option><option value="active">Active</option><option value="suspended">Suspended</option><option value="rejected">Rejected</option>
        </select>
        <label className="flex items-center gap-1 text-sm">Registered from <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="rounded-lg border border-gray-300 p-1.5" /></label>
      </div>
      <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500"><tr><th className="p-3">Pharmacy</th><th className="p-3">Licence</th><th className="p-3">District</th><th className="p-3">Registered</th><th className="p-3">Status</th><th className="p-3">Stock</th></tr></thead>
          <tbody className="divide-y divide-gray-100">{t.data?.items.map((r: any) => (
            <tr key={r.tenant_id}>
              <td className="p-3"><Link to={`/admin/tenants/${r.tenant_id}`} className="font-semibold text-accent hover:underline">{r.name}</Link> {r.is_demo && <Badge tone="amber">demo</Badge>}<div className="text-xs text-gray-500">/{r.slug}</div></td>
              <td className="p-3 font-mono text-xs">{r.licence_number}</td><td className="p-3">{r.locality ? `${r.locality}, ` : ''}{r.district}</td>
              <td className="p-3">{fmt(r.created_at, false)}</td>
              <td className="p-3"><Badge tone={STATUS_TONE[r.status]}>{r.status.replace('_', ' ')}</Badge></td>
              <td className="p-3"><Badge tone={freshTone(r.freshness)}>{r.freshness}</Badge></td>
            </tr>))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function AdminTenant() {
  const { id } = useParams()
  const qc = useQueryClient()
  const [reason, setReason] = useState('')
  const t = useQuery({ queryKey: ['admin-tenant', id], queryFn: () => api.get(`/api/v1/admin/tenants/${id}`) })
  const status = useMutation({ mutationFn: (s: string) => api.patch(`/api/v1/admin/tenants/${id}/status`, { status: s, reason: reason || undefined }), onSuccess: () => qc.invalidateQueries() })
  const verify = useMutation({ mutationFn: (v: { e: string; id: string; s: string }) => api.post(`/api/v1/admin/verify/${v.e}/${v.id}`, { status: v.s }), onSuccess: () => qc.invalidateQueries() })
  const openDoc = async (docId: string) => window.open((await api.get(`/api/v1/admin/documents/${docId}/url`)).url, '_blank', 'noopener')
  if (!t.data) return <ErrorBox error={t.error} />
  const d = t.data
  const V = ({ e, rid, s }: { e: string; rid: string; s: string }) => (
    <span className="inline-flex items-center gap-1"><Badge tone={s === 'verified' ? 'green' : s === 'rejected' ? 'red' : 'gray'}>{s}</Badge>
      <Button variant="ghost" onClick={() => verify.mutate({ e, id: rid, s: 'verified' })}>Verify</Button>
      <Button variant="ghost" onClick={() => verify.mutate({ e, id: rid, s: 'rejected' })}>Reject</Button></span>
  )
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3"><h1 className="text-2xl font-bold">{d.name}</h1><Badge tone={STATUS_TONE[d.status]}>{d.status.replace('_', ' ')}</Badge></div>
      <Card title="Registration decision">
        <p className="mb-2 text-sm text-gray-600">Approval makes the public page live. Billing status is separate and does not affect approval.</p>
        <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (shown to the owner)" className="mb-2 min-h-10 w-full rounded-lg border border-gray-300 px-3" />
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => status.mutate('active')}>Approve / reactivate</Button>
          <Button variant="secondary" onClick={() => status.mutate('rejected')}>Reject</Button>
          <Button variant="danger" onClick={() => status.mutate('suspended')}>Suspend</Button>
        </div>
        <ErrorBox error={status.error ?? verify.error} />
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Profile">
          <dl className="space-y-1 text-sm"><div>Address: {d.address}, {d.district}</div><div>Licence holder: {d.licence_holder_name}</div><div>Phone: {d.phone}</div>
            <div>Profile: <V e="profile" rid={id!} s={d.profile_verification} /></div></dl>
        </Card>
        <Card title="Licences">{d.licences.map((l: any) => <div key={l.id} className="text-sm"><span className="font-mono">{l.number}</span> · until {l.valid_until ?? '—'} <V e="licence" rid={l.id} s={l.status} />{l.document_id && <Button variant="ghost" onClick={() => openDoc(l.document_id)}>View document</Button>}</div>)}</Card>
        <Card title="Pharmacists">{d.pharmacists.map((p: any) => <div key={p.id} className="text-sm">{p.name} · <span className="font-mono">{p.registration_number}</span> · {p.council} <V e="pharmacist" rid={p.id} s={p.status} /></div>)}
          <p className="mt-2 text-xs text-gray-500">Mark "verified" only after checking the registration with the State Pharmacy Council.</p></Card>
        <Card title="Documents">{d.documents.length === 0 ? <p className="text-sm text-gray-500">None uploaded.</p> : d.documents.map((x: any) => (
          <div key={x.id} className="flex items-center gap-2 text-sm">{x.kind} <Badge>{x.scan_status}</Badge><V e="document" rid={x.id} s={x.status} /><Button variant="ghost" onClick={() => openDoc(x.id)}>Open</Button></div>))}
        </Card>
        {d.subscription && <Card title="Subscription"><p className="text-sm">{d.subscription.plan} · {d.subscription.status} · payment {d.subscription.payment_status} · renews {d.subscription.current_period_end ?? '—'}</p></Card>}
      </div>
    </div>
  )
}

const FLAGS: Record<string, string> = {
  stock_not_published: 'Weekly stock not published', missing_pharmacist: 'Missing pharmacist', missing_pharmacist_photo: 'Missing pharmacist photo',
  missing_licence: 'Missing licence', unverified_records: 'Unverified records', expired_documents: 'Expired documents',
}

export function AdminCompliance() {
  const [flag, setFlag] = useState(new URLSearchParams(window.location.search).get('flag') ?? '')
  const c = useQuery({ queryKey: ['compliance', flag], queryFn: () => api.get(`/api/v1/admin/compliance/overview${flag ? `?flag=${flag}` : ''}`) })
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Compliance monitoring</h1>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => api.download(`/api/v1/admin/compliance/report.csv${flag ? `?flag=${flag}` : ''}`, 'compliance.csv')}><Download size={16} />CSV</Button>
          <Button variant="secondary" onClick={() => api.download(`/api/v1/admin/compliance/report.pdf${flag ? `?flag=${flag}` : ''}`, 'compliance.pdf')}><Download size={16} />PDF</Button>
        </div>
      </div>
      <p className="text-sm text-gray-500">{c.data?.note}</p>
      <div className="flex flex-wrap gap-2">
        <Button variant={flag ? 'secondary' : 'primary'} onClick={() => setFlag('')}>All</Button>
        {Object.entries(FLAGS).map(([k, l]) => <Button key={k} variant={flag === k ? 'primary' : 'secondary'} onClick={() => setFlag(k)}>{l} ({c.data?.counts[k] ?? 0})</Button>)}
      </div>
      <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500"><tr><th className="p-3">Pharmacy</th><th className="p-3">District</th><th className="p-3">Last published</th><th className="p-3">Flags</th></tr></thead>
          <tbody className="divide-y divide-gray-100">{c.data?.items.map((r: any) => (
            <tr key={r.tenant_id}><td className="p-3"><Link className="font-semibold text-accent" to={`/admin/tenants/${r.tenant_id}`}>{r.name}</Link></td><td className="p-3">{r.district}</td>
              <td className="p-3">{fmt(r.last_published_at)} <Badge tone={freshTone(r.freshness)}>{r.freshness}</Badge></td>
              <td className="p-3"><div className="flex flex-wrap gap-1">{r.flags.map((f: string) => <Badge key={f} tone="red">{FLAGS[f]}</Badge>)}</div></td></tr>))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function AdminRegulatory() {
  const qc = useQueryClient()
  const h = useQuery({ queryKey: ['reg-history'], queryFn: () => api.get('/api/v1/admin/regulatory-config/history') })
  const [text, setText] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const save = useMutation({ mutationFn: () => api.post('/api/v1/admin/regulatory-config', { config: JSON.parse(text!), change_note: note }), onSuccess: () => { setText(null); setNote(''); qc.invalidateQueries() } })
  if (!h.data) return null
  const cur = h.data[0]
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Regulatory configuration</h1>
      <p className="text-sm text-gray-600">Field classes: <code>reported_mandatory</code>, <code>platform_required</code>, <code>optional</code>, <code>confidential</code>. Update this once the original UP FSDA circular has been checked. Every change creates a new version, and each publication records the version it used.</p>
      <Card title={`Current: version ${cur.version}`}>
        <textarea className="h-96 w-full rounded-lg border border-gray-300 p-3 font-mono text-xs" value={text ?? JSON.stringify(cur.config, null, 2)} onChange={(e) => setText(e.target.value)} aria-label="Config JSON" />
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Change note (e.g. verified against circular dated …)" className="mt-2 min-h-10 w-full rounded-lg border border-gray-300 px-3" />
        <ErrorBox error={save.error} />
        <Button className="mt-2" disabled={!text || note.length < 5} onClick={() => save.mutate()}>Save as new version</Button>
      </Card>
      <Card title="History">{h.data.map((r: any) => <p key={r.version} className="text-sm">v{r.version} · {fmt(r.created_at)} · {r.change_note}</p>)}</Card>
    </div>
  )
}
