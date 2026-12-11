import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, ExternalLink, Megaphone, Send } from 'lucide-react'
import { api, fmt } from '../api'
import { Badge, BarList, Button, Card, Empty, ErrorBox, Field, PageHeader, Pager, RulesChecklist, Stat, Table, Tabs, WeeklyBars, actionLabel, freshTone } from '../ui'

const STATUS_TONE: Record<string, 'green' | 'amber' | 'red' | 'gray'> = { active: 'green', pending_verification: 'amber', rejected: 'red', suspended: 'red' }
const FRESH: Record<string, string> = { current: 'Up to date', due: 'Due soon', overdue: 'Overdue', never: 'Never published' }

function downloadCsv(name: string, rows: Record<string, unknown>[]) {
  if (!rows.length) return
  const cols = Object.keys(rows[0])
  const esc = (v: unknown) => { const t = v == null ? '' : Array.isArray(v) ? v.join('; ') : String(v); return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t }
  const csv = [cols.join(','), ...rows.map((r) => cols.map((c) => esc(r[c])).join(','))].join('\n')
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
  a.download = name
  a.click()
}

// ------------------------------------------------------------------ overview
export function AdminOverview() {
  const m = useQuery({ queryKey: ['admin-metrics'], queryFn: () => api.get('/api/v1/admin/metrics'), refetchInterval: 30_000 })
  const a = useQuery({ queryKey: ['admin-analytics'], queryFn: () => api.get('/api/v1/admin/analytics'), refetchInterval: 60_000 })
  if (!m.data) return <ErrorBox error={m.error} />
  const x = m.data
  const y = a.data
  const activeTotal = y ? Object.values(y.freshness as Record<string, number>).reduce((s, n) => s + n, 0) : 0
  return (
    <div className="space-y-6">
      <PageHeader title="Platform overview" subtitle="Live view of every pharmacy on Dawayein. Refreshes every 30 seconds."
        actions={<><Link to="/admin/verification"><Button>Review pending ({x.pending_verification})</Button></Link><Link to="/admin/announcements"><Button variant="secondary"><Megaphone size={16} />Announce</Button></Link></>} />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Link to="/admin/tenants"><Stat label="Registered pharmacies" value={x.total_pharmacies} /></Link>
        <Link to="/admin/tenants?status=active"><Stat label="Active" value={x.active_pharmacies} tone="green" /></Link>
        <Link to="/admin/verification"><Stat label="Pending verification" value={x.pending_verification} tone="amber" /></Link>
        <Link to="/admin/compliance?flag=stock_not_published"><Stat label="Overdue stock updates" value={x.overdue_stock_updates} tone="red" /></Link>
        <Stat label="Medicine records" value={x.total_medicine_records.toLocaleString('en-IN')} />
        <Link to="/admin/publications"><Stat label="Publications (7 days)" value={y?.publications_7d ?? '…'} tone="blue" /></Link>
        <Link to="/admin/users"><Stat label="Users active (7 days)" value={y ? `${y.users_active_7d} / ${y.users_total}` : '…'} /></Link>
        <Link to="/admin/imports?status=failed"><Stat label="Failed imports" value={x.failed_imports} tone="red" /></Link>
      </div>
      {y && (
        <>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="New registrations per week"><WeeklyBars data={y.registrations} label="Registrations" /></Card>
            <Card title="Stock publications per week"><WeeklyBars data={y.publications} label="Publications" /></Card>
            <Card title="Pharmacies publishing per week"><WeeklyBars data={y.publications} valueKey="pharmacies" label="Pharmacies" /></Card>
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Stock freshness (active pharmacies)">
              {activeTotal === 0 ? <Empty>No active pharmacies yet.</Empty> : (
                <ul className="space-y-2 text-sm">{(['current', 'due', 'overdue', 'never'] as const).map((k) => (
                  <li key={k} className="flex items-center justify-between"><Badge tone={freshTone(k)}>{FRESH[k]}</Badge>
                    <span className="font-semibold tabular-nums">{y.freshness[k] ?? 0} <span className="font-normal text-gray-500">({Math.round(((y.freshness[k] ?? 0) / activeTotal) * 100)}%)</span></span></li>))}
                </ul>)}
              <p className="mt-3 text-xs text-gray-500">"Never" and "Overdue" count as not meeting the weekly update rule.</p>
            </Card>
            <Card title="Waiting for approval" actions={<Link to="/admin/verification" className="text-sm text-accent">All</Link>}>
              {y.pending_queue.length === 0 ? <Empty>Nothing pending.</Empty> : (
                <ul className="divide-y divide-gray-100 text-sm">{y.pending_queue.map((r: any) => (
                  <li key={r.tenant_id} className="flex justify-between py-2"><Link className="font-semibold text-accent" to={`/admin/tenants/${r.tenant_id}`}>{r.name}</Link><span className="text-gray-500">{r.district} · {fmt(r.created_at, false)}</span></li>))}
                </ul>)}
            </Card>
            <Card title="Recent activity" actions={<Link to="/admin/audit" className="text-sm text-accent">Audit log</Link>}>
              <ul className="space-y-2 text-sm">{y.recent_activity.map((r: any, i: number) => (
                <li key={i}><span className="font-medium">{actionLabel(r.action)}</span>{r.pharmacy && <> · {r.tenant_id ? <Link className="text-accent" to={`/admin/tenants/${r.tenant_id}`}>{r.pharmacy}</Link> : r.pharmacy}</>}
                  <div className="text-xs text-gray-500">{r.actor ?? 'system'} · {fmt(r.created_at)}</div></li>))}
              </ul>
            </Card>
          </div>
          <Card title="Coverage by district">
            <Table head={['District', 'Pharmacies', 'Active', 'Pending', 'Overdue']}>
              {y.districts.map((d: any) => (
                <tr key={d.district}><td className="p-3"><Link className="text-accent" to={`/admin/tenants?district=${encodeURIComponent(d.district)}`}>{d.district}</Link></td>
                  <td className="p-3 tabular-nums">{d.total}</td><td className="p-3 tabular-nums">{d.active}</td><td className="p-3 tabular-nums">{d.pending}</td>
                  <td className="p-3 tabular-nums">{d.overdue ? <Badge tone="red">{d.overdue}</Badge> : 0}</td></tr>))}
            </Table>
          </Card>
        </>
      )}
      <p className="text-xs text-gray-500">API: {x.api_health} · Background jobs: {x.job_health.status}</p>
    </div>
  )
}

// ------------------------------------------------------------------ verification queue
export function AdminVerification() {
  const pend = useQuery({ queryKey: ['admin-tenants', 'pending'], queryFn: () => api.get('/api/v1/admin/tenants?page_size=100&status=pending_verification') })
  const unv = useQuery({ queryKey: ['compliance', 'unverified_records'], queryFn: () => api.get('/api/v1/admin/compliance/overview?flag=unverified_records') })
  return (
    <div className="space-y-4">
      <PageHeader title="Verification queue" subtitle="Approve new pharmacies and check licences, pharmacists and profile changes. Open a pharmacy to see its documents." />
      <Card title={`New registrations (${pend.data?.total ?? 0})`}>
        {pend.data?.items.length === 0 ? <Empty>No new registrations waiting.</Empty> : (
          <Table head={['Pharmacy', 'Licence', 'District', 'Registered', '']}>
            {pend.data?.items.map((r: any) => (
              <tr key={r.tenant_id}><td className="p-3 font-semibold">{r.name}</td><td className="p-3 font-mono text-xs">{r.licence_number}</td><td className="p-3">{r.district}</td>
                <td className="p-3">{fmt(r.created_at)}</td><td className="p-3 text-right"><Link to={`/admin/tenants/${r.tenant_id}`}><Button variant="secondary">Review</Button></Link></td></tr>))}
          </Table>)}
      </Card>
      <Card title={`Records still unverified (${unv.data?.items.length ?? 0})`}>
        {unv.data?.items.length === 0 ? <Empty>Everything is verified.</Empty> : (
          <Table head={['Pharmacy', 'Status', 'Needs checking', '']}>
            {unv.data?.items.map((r: any) => (
              <tr key={r.tenant_id}><td className="p-3 font-semibold">{r.name}</td><td className="p-3"><Badge tone={STATUS_TONE[r.status]}>{r.status.replace('_', ' ')}</Badge></td>
                <td className="p-3"><div className="flex flex-wrap gap-1">{r.unverified.map((u: string) => <Badge key={u} tone="amber">{u}</Badge>)}</div></td>
                <td className="p-3 text-right"><Link to={`/admin/tenants/${r.tenant_id}?tab=verification`}><Button variant="secondary">Verify</Button></Link></td></tr>))}
          </Table>)}
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ pharmacies list
export function AdminTenants() {
  const [sp, setSp] = useSearchParams()
  const [q, setQ] = useState('')
  const status = sp.get('status') ?? ''
  const district = sp.get('district') ?? ''
  const [from, setFrom] = useState('')
  const [page, setPage] = useState(1)
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); setSp(n); setPage(1) }
  const t = useQuery({
    queryKey: ['admin-tenants', q, status, district, from, page],
    queryFn: () => api.get(`/api/v1/admin/tenants?page=${page}&page_size=50&q=${encodeURIComponent(q)}${status ? `&status=${status}` : ''}${district ? `&district=${encodeURIComponent(district)}` : ''}${from ? `&registered_from=${from}` : ''}`),
  })
  return (
    <div className="space-y-4">
      <PageHeader title="Pharmacies" subtitle={t.data ? `${t.data.total} found` : undefined}
        actions={<Button variant="secondary" disabled={!t.data?.items.length} onClick={() => downloadCsv('pharmacies.csv', t.data.items)}><Download size={16} />Export this page</Button>} />
      <div className="flex flex-wrap gap-2">
        <input value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} placeholder="Name, licence no., town or district" className="min-h-10 min-w-72 flex-1 rounded-lg border border-gray-300 px-3" aria-label="Search" />
        <select value={status} onChange={(e) => set('status', e.target.value)} className="rounded-lg border border-gray-300 px-2" aria-label="Status">
          <option value="">All statuses</option><option value="pending_verification">Pending</option><option value="active">Active</option><option value="suspended">Suspended</option><option value="rejected">Rejected</option>
        </select>
        <input value={district} onChange={(e) => set('district', e.target.value)} placeholder="District" className="min-h-10 w-40 rounded-lg border border-gray-300 px-3" aria-label="District" />
        <label className="flex items-center gap-1 text-sm">Registered from <input type="date" value={from} onChange={(e) => { setFrom(e.target.value); setPage(1) }} className="rounded-lg border border-gray-300 p-1.5" /></label>
      </div>
      <Table head={['Pharmacy', 'Licence', 'District', 'Registered', 'Status', 'Stock']} empty={t.data?.total === 0 && <Empty>No pharmacies match.</Empty>}>
        {t.data?.items.map((r: any) => (
          <tr key={r.tenant_id}>
            <td className="p-3"><Link to={`/admin/tenants/${r.tenant_id}`} className="font-semibold text-accent hover:underline">{r.name}</Link> {r.is_demo && <Badge tone="amber">demo</Badge>}<div className="text-xs text-gray-500">/{r.slug} · {r.category}</div></td>
            <td className="p-3 font-mono text-xs">{r.licence_number}</td><td className="p-3">{r.locality ? `${r.locality}, ` : ''}{r.district}</td>
            <td className="p-3">{fmt(r.created_at, false)}</td>
            <td className="p-3"><Badge tone={STATUS_TONE[r.status]}>{r.status.replace('_', ' ')}</Badge></td>
            <td className="p-3"><Badge tone={freshTone(r.freshness)}>{FRESH[r.freshness] ?? r.freshness}</Badge></td>
          </tr>))}
      </Table>
      {t.data && <Pager page={page} total={t.data.total} size={50} onPage={setPage} />}
    </div>
  )
}

export function AdminTenant() {
  const { id } = useParams()
  const qc = useQueryClient()
  const [sp, setSp] = useSearchParams()
  const tab = (sp.get('tab') ?? 'overview') as 'overview' | 'verification' | 'rules' | 'stock' | 'team' | 'activity'
  const [reason, setReason] = useState('')
  const [notice, setNotice] = useState({ title: '', body: '' })
  const t = useQuery({ queryKey: ['admin-tenant', id], queryFn: () => api.get(`/api/v1/admin/tenants/${id}`) })
  const rules = useQuery({ queryKey: ['admin-tenant-rules', id], queryFn: () => api.get(`/api/v1/admin/tenants/${id}/compliance`), retry: false })
  const status = useMutation({ mutationFn: (s: string) => api.patch(`/api/v1/admin/tenants/${id}/status`, { status: s, reason: reason || undefined }), onSuccess: () => { setReason(''); qc.invalidateQueries() } })
  const verify = useMutation({ mutationFn: (v: { e: string; id: string; s: string }) => api.post(`/api/v1/admin/verify/${v.e}/${v.id}`, { status: v.s }), onSuccess: () => qc.invalidateQueries() })
  const send = useMutation({ mutationFn: () => api.post('/api/v1/admin/announcements', { ...notice, tenant_ids: [id] }), onSuccess: () => setNotice({ title: '', body: '' }) })
  const openDoc = async (docId: string) => window.open((await api.get(`/api/v1/admin/documents/${docId}/url`)).url, '_blank', 'noopener')
  if (!t.data) return <ErrorBox error={t.error} />
  const d = t.data
  const st = d.stats
  const V = ({ e, rid, s }: { e: string; rid: string; s: string }) => (
    <span className="inline-flex items-center gap-1"><Badge tone={s === 'verified' ? 'green' : s === 'rejected' ? 'red' : 'gray'}>{s}</Badge>
      <Button variant="ghost" onClick={() => verify.mutate({ e, id: rid, s: 'verified' })}>Verify</Button>
      <Button variant="ghost" onClick={() => verify.mutate({ e, id: rid, s: 'rejected' })}>Reject</Button></span>
  )
  return (
    <div className="space-y-4">
      <Link to="/admin/tenants" className="text-sm text-accent">← All pharmacies</Link>
      <PageHeader title={<span className="flex flex-wrap items-center gap-3">{d.name}<Badge tone={STATUS_TONE[d.status]}>{d.status.replace('_', ' ')}</Badge>{d.is_demo && <Badge tone="amber">demo</Badge>}</span>}
        subtitle={<a href={d.public_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent">{d.public_url}<ExternalLink size={14} /></a>} />
      {d.status_reason && <p className="text-sm text-gray-600">Last status reason: {d.status_reason}</p>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Medicines" value={st.medicines} /><Stat label="Low stock" value={st.low_stock} tone="amber" /><Stat label="Out of stock" value={st.out_of_stock} tone="red" />
        <Stat label="Publications" value={st.publications} tone="blue" />
        <Stat label="Stock status" value={<span className="text-base">{FRESH[st.freshness.status]}</span>} tone={st.freshness.status === 'current' ? 'green' : st.freshness.status === 'due' ? 'blue' : 'red'} />
      </div>
      <Tabs value={tab} onChange={(k) => setSp({ tab: k })} tabs={[['overview', 'Overview'], ['verification', 'Verification'], ...(rules.data ? [['rules', 'FSDA checklist'] as ['rules', string]] : []), ['stock', 'Stock & publications'], ['team', 'Team'], ['activity', 'Activity']]} />
      <ErrorBox error={status.error ?? verify.error ?? send.error} />
      {tab === 'overview' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Registration decision">
            <p className="mb-2 text-sm text-gray-600">Approval makes the public page live. Billing status is separate and does not affect approval.</p>
            <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (shown to the owner)" className="mb-2 min-h-10 w-full rounded-lg border border-gray-300 px-3" />
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => status.mutate('active')}>Approve / reactivate</Button>
              <Button variant="secondary" onClick={() => status.mutate('rejected')}>Reject</Button>
              <Button variant="danger" onClick={() => confirm('Suspend this pharmacy? Its public page goes offline and the owner loses access.') && status.mutate('suspended')}>Suspend</Button>
            </div>
          </Card>
          <Card title="Profile">
            <dl className="grid grid-cols-3 gap-x-3 gap-y-1 text-sm">
              {[['Address', `${d.address ?? '—'}${d.locality ? `, ${d.locality}` : ''}, ${d.district ?? ''} ${d.pincode ?? ''}`], ['Licence holder', d.licence_holder_name], ['Phone', d.phone], ['WhatsApp', d.whatsapp], ['Email', d.email], ['GSTIN', d.gstin], ['Category', d.category], ['Registered', fmt(d.created_at)]].map(([k, v]) => (
                <div key={k} className="contents"><dt className="text-gray-500">{k}</dt><dd className="col-span-2">{v || '—'}</dd></div>))}
            </dl>
          </Card>
          <Card title="Send a notice to this pharmacy">
            <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); send.mutate() }}>
              <Field label="Title" value={notice.title} onChange={(e) => setNotice({ ...notice, title: e.target.value })} required minLength={3} />
              <label className="block text-sm"><span className="mb-1 block font-medium text-gray-700">Message</span>
                <textarea className="h-24 w-full rounded-lg border border-gray-300 p-2" value={notice.body} onChange={(e) => setNotice({ ...notice, body: e.target.value })} required minLength={3} /></label>
              <Button disabled={send.isPending}><Send size={16} />Send</Button>{send.isSuccess && <span className="ml-2 text-sm text-emerald-700">Sent.</span>}
            </form>
          </Card>
          <Card title="Subscription">
            {d.subscription ? <dl className="grid grid-cols-2 gap-1 text-sm"><dt className="text-gray-500">Plan</dt><dd>{d.subscription.plan}</dd><dt className="text-gray-500">Status</dt><dd>{d.subscription.status}</dd>
              <dt className="text-gray-500">Payment</dt><dd>{d.subscription.payment_status}</dd><dt className="text-gray-500">Renews</dt><dd>{d.subscription.current_period_end ?? '—'}</dd></dl> : <Empty>No subscription.</Empty>}
          </Card>
        </div>
      )}
      {tab === 'verification' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Profile"><p className="text-sm">Business details: <V e="profile" rid={id!} s={d.profile_verification} /></p></Card>
          <Card title="Licences">{d.licences.length === 0 ? <Empty>No licence on file.</Empty> : d.licences.map((l: any) => <div key={l.id} className="text-sm"><span className="font-mono">{l.number}</span> · until {l.valid_until ?? '—'} <V e="licence" rid={l.id} s={l.status} />{l.document_id && <Button variant="ghost" onClick={() => openDoc(l.document_id)}>View document</Button>}</div>)}</Card>
          <Card title="Pharmacists">{d.pharmacists.length === 0 ? <Empty>No pharmacist added.</Empty> : d.pharmacists.map((p: any) => <div key={p.id} className="text-sm">{p.name} · <span className="font-mono">{p.registration_number}</span> · {p.council} <V e="pharmacist" rid={p.id} s={p.status} /></div>)}
            <p className="mt-2 text-xs text-gray-500">Mark "verified" only after checking the registration with the State Pharmacy Council.</p></Card>
          <Card title="Documents">{d.documents.length === 0 ? <Empty>None uploaded.</Empty> : d.documents.map((x: any) => (
            <div key={x.id} className="flex flex-wrap items-center gap-2 text-sm">{x.kind.replace('_', ' ')} <Badge>{x.scan_status}</Badge><V e="document" rid={x.id} s={x.status} /><Button variant="ghost" onClick={() => openDoc(x.id)}>Open</Button></div>))}
          </Card>
        </div>
      )}
      {tab === 'rules' && <Card><RulesChecklist data={rules.data} /></Card>}
      {tab === 'stock' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Recent publications">{d.publications.length === 0 ? <Empty>Never published.</Empty> : (
            <table className="w-full text-sm"><tbody>{d.publications.map((p: any) => <tr key={p.id} className="border-b border-gray-100"><td className="p-2 font-semibold">v{p.version}</td><td className="p-2">{fmt(p.published_at)}</td><td className="p-2">{p.available_count}/{p.item_count} available</td><td className="p-2 text-gray-500">{p.client_platform}</td></tr>)}</tbody></table>)}</Card>
          <Card title="Recent bulk uploads">{d.imports.length === 0 ? <Empty>No uploads.</Empty> : (
            <table className="w-full text-sm"><tbody>{d.imports.map((i: any) => <tr key={i.id} className="border-b border-gray-100"><td className="p-2">{fmt(i.created_at)}</td><td className="p-2 truncate">{i.filename}</td><td className="p-2">{i.valid_rows}/{i.total_rows}</td><td className="p-2"><Badge tone={i.status === 'applied' ? 'green' : i.status === 'failed' ? 'red' : 'gray'}>{i.status}</Badge></td></tr>)}</tbody></table>)}</Card>
        </div>
      )}
      {tab === 'team' && (
        <Table head={['Name', 'Mobile', 'Role', 'Account']}>
          {d.team.map((u: any) => <tr key={u.user_id}><td className="p-3">{u.full_name ?? '—'}</td><td className="p-3 font-mono text-xs">{u.mobile}</td><td className="p-3"><Badge tone={u.role === 'owner' ? 'blue' : 'gray'}>{u.role}</Badge></td><td className="p-3">{u.is_active ? <Badge tone="green">active</Badge> : <Badge tone="red">disabled</Badge>}</td></tr>)}
        </Table>
      )}
      {tab === 'activity' && (
        <Card>{d.activity.length === 0 ? <Empty>No activity.</Empty> : (
          <ul className="divide-y divide-gray-100 text-sm">{d.activity.map((a: any, i: number) => <li key={i} className="flex justify-between gap-3 py-2"><span>{actionLabel(a.action)} <span className="text-gray-500">by {a.actor ?? 'system'}</span></span><span className="text-gray-500">{fmt(a.created_at)}</span></li>)}</ul>)}
          <Link to={`/admin/audit?tenant=${id}`} className="mt-2 inline-block text-sm text-accent">Full audit log</Link>
        </Card>
      )}
    </div>
  )
}

const FLAGS: Record<string, string> = {
  stock_not_published: 'Weekly stock not published', missing_pharmacist: 'Missing pharmacist', missing_pharmacist_photo: 'Missing pharmacist photo',
  missing_licence: 'Missing licence', unverified_records: 'Unverified records', expired_documents: 'Expired documents',
}

export function AdminCompliance() {
  const [sp] = useSearchParams()
  const [flag, setFlag] = useState(sp.get('flag') ?? '')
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

// ------------------------------------------------------------------ platform feeds
export function AdminPublications() {
  const [page, setPage] = useState(1)
  const p = useQuery({ queryKey: ['admin-pubs', page], queryFn: () => api.get(`/api/v1/admin/publications?page=${page}&page_size=50`), refetchInterval: 60_000 })
  return (
    <div className="space-y-4">
      <PageHeader title="Stock publications" subtitle="Every weekly stock list published on the platform, newest first. Publications are permanent and cannot be edited." />
      <Table head={['Pharmacy', 'Version', 'Published', 'By', 'Items', 'Available', 'From', 'Rules']} empty={p.data?.total === 0 && <Empty>No publications yet.</Empty>}>
        {p.data?.items.map((r: any) => (
          <tr key={r.id}><td className="p-3"><Link className="font-semibold text-accent" to={`/admin/tenants/${r.tenant_id}?tab=stock`}>{r.name}</Link></td><td className="p-3">v{r.version}</td><td className="p-3">{fmt(r.published_at)}</td>
            <td className="p-3">{r.published_by_name}</td><td className="p-3 tabular-nums">{r.item_count}</td><td className="p-3 tabular-nums">{r.available_count}</td><td className="p-3">{r.client_platform}</td><td className="p-3 text-gray-500">v{r.regulatory_config_version}</td></tr>))}
      </Table>
      {p.data && <Pager page={page} total={p.data.total} size={50} onPage={setPage} />}
    </div>
  )
}

export function AdminImports() {
  const [sp, setSp] = useSearchParams()
  const status = sp.get('status') ?? ''
  const [page, setPage] = useState(1)
  const im = useQuery({ queryKey: ['admin-imports', status, page], queryFn: () => api.get(`/api/v1/admin/imports?page=${page}&page_size=50${status ? `&status=${status}` : ''}`) })
  return (
    <div className="space-y-4">
      <PageHeader title="Bulk uploads" subtitle="CSV and Excel stock uploads from every pharmacy. Failed uploads often mean the owner needs help with the template." />
      <div className="flex flex-wrap gap-2">{[['', 'All'], ['validated', 'Awaiting confirm'], ['applied', 'Applied'], ['failed', 'Failed'], ['cancelled', 'Cancelled']].map(([k, l]) => (
        <Button key={k} variant={status === k ? 'primary' : 'secondary'} onClick={() => { setSp(k ? { status: k } : {}); setPage(1) }}>{l}</Button>))}</div>
      <Table head={['Pharmacy', 'File', 'Uploaded', 'Rows', 'Errors', 'New / updated', 'Status']} empty={im.data?.total === 0 && <Empty>No uploads.</Empty>}>
        {im.data?.items.map((r: any) => (
          <tr key={r.id}><td className="p-3"><Link className="font-semibold text-accent" to={`/admin/tenants/${r.tenant_id}?tab=stock`}>{r.name}</Link></td><td className="max-w-48 truncate p-3">{r.filename}</td><td className="p-3">{fmt(r.created_at)}</td>
            <td className="p-3 tabular-nums">{r.valid_rows}/{r.total_rows}</td><td className="p-3 tabular-nums">{r.error_rows}</td><td className="p-3 tabular-nums">{r.to_create} / {r.to_update}</td>
            <td className="p-3"><Badge tone={r.status === 'applied' ? 'green' : r.status === 'failed' ? 'red' : 'gray'}>{r.status}</Badge></td></tr>))}
      </Table>
      {im.data && <Pager page={page} total={im.data.total} size={50} onPage={setPage} />}
    </div>
  )
}

// ------------------------------------------------------------------ users
export function AdminUsers() {
  const qc = useQueryClient()
  const [q, setQ] = useState('')
  const [role, setRole] = useState('')
  const [page, setPage] = useState(1)
  const u = useQuery({ queryKey: ['admin-users', q, role, page], queryFn: () => api.get(`/api/v1/admin/users?page=${page}&page_size=50&q=${encodeURIComponent(q)}${role ? `&role=${role}` : ''}`) })
  const patch = useMutation({ mutationFn: (v: { id: string; body: object }) => api.patch(`/api/v1/admin/users/${v.id}`, v.body), onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-users'] }) })
  return (
    <div className="space-y-4">
      <PageHeader title="Users" subtitle="Everyone with a Dawayein login. Disabling an account logs it out of every device straight away." />
      <div className="flex flex-wrap gap-2">
        <input value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} placeholder="Name or mobile" className="min-h-10 min-w-64 flex-1 rounded-lg border border-gray-300 px-3" aria-label="Search users" />
        <select value={role} onChange={(e) => { setRole(e.target.value); setPage(1) }} className="rounded-lg border border-gray-300 px-2" aria-label="Role">
          <option value="">All users</option><option value="owner">Pharmacy owners</option><option value="staff">Staff</option><option value="super_admin">Platform admins</option><option value="none">No pharmacy yet</option>
        </select>
      </div>
      <ErrorBox error={patch.error} />
      <Table head={['User', 'Pharmacies', 'Joined', 'Last seen', 'Status', '']} empty={u.data?.total === 0 && <Empty>No users match.</Empty>}>
        {u.data?.items.map((r: any) => (
          <tr key={r.id}>
            <td className="p-3"><span className="font-semibold">{r.full_name ?? '—'}</span> {r.is_super_admin && <Badge tone="blue">admin</Badge>}<div className="font-mono text-xs text-gray-500">{r.mobile}</div></td>
            <td className="p-3">{r.pharmacies.length === 0 ? <span className="text-gray-400">—</span> : r.pharmacies.map((p: any) => <div key={p.tenant_id}><Link className="text-accent" to={`/admin/tenants/${p.tenant_id}`}>{p.name}</Link> <span className="text-xs text-gray-500">{p.role}</span></div>)}</td>
            <td className="p-3">{fmt(r.created_at, false)}</td><td className="p-3">{fmt(r.last_seen_at)}</td>
            <td className="p-3">{r.is_active ? <Badge tone="green">active</Badge> : <Badge tone="red">disabled</Badge>}</td>
            <td className="space-x-1 whitespace-nowrap p-3 text-right">
              <Button variant="ghost" onClick={() => patch.mutate({ id: r.id, body: { is_active: !r.is_active } })}>{r.is_active ? 'Disable' : 'Enable'}</Button>
              <Button variant="ghost" onClick={() => confirm(r.is_super_admin ? 'Remove platform admin rights?' : 'Give this user full platform admin rights?') && patch.mutate({ id: r.id, body: { is_super_admin: !r.is_super_admin } })}>{r.is_super_admin ? 'Remove admin' : 'Make admin'}</Button>
            </td>
          </tr>))}
      </Table>
      {u.data && <Pager page={page} total={u.data.total} size={50} onPage={setPage} />}
    </div>
  )
}

// ------------------------------------------------------------------ announcements
export function AdminAnnouncements() {
  const qc = useQueryClient()
  const [f, setF] = useState({ title: '', body: '', status: 'active', district: '', only_overdue: false })
  const h = useQuery({ queryKey: ['announcements'], queryFn: () => api.get('/api/v1/admin/announcements') })
  const send = useMutation({
    mutationFn: () => api.post('/api/v1/admin/announcements', { title: f.title, body: f.body, status: f.status || undefined, district: f.district || undefined, only_overdue: f.only_overdue }),
    onSuccess: () => { setF({ ...f, title: '', body: '' }); qc.invalidateQueries({ queryKey: ['announcements'] }) },
  })
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="New announcement">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); confirm('Send this notice now? It goes to the app and dashboard of every matching pharmacy.') && send.mutate() }}>
          <Field label="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} required minLength={3} maxLength={200} />
          <label className="block text-sm"><span className="mb-1 block font-medium text-gray-700">Message</span>
            <textarea className="h-32 w-full rounded-lg border border-gray-300 p-2" value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} required minLength={3} maxLength={2000} /></label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm"><span className="mb-1 block font-medium text-gray-700">Pharmacy status</span>
              <select className="min-h-10 w-full rounded-lg border border-gray-300 px-2" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
                <option value="">Any</option><option value="active">Active</option><option value="pending_verification">Pending</option><option value="suspended">Suspended</option></select></label>
            <Field label="District (optional)" value={f.district} onChange={(e) => setF({ ...f, district: e.target.value })} />
          </div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-5 w-5" checked={f.only_overdue} onChange={(e) => setF({ ...f, only_overdue: e.target.checked })} />Only pharmacies whose weekly stock update is overdue</label>
          <ErrorBox error={send.error} />
          <Button disabled={send.isPending}><Megaphone size={16} />Send announcement</Button>
          {send.data && <p className="text-sm text-emerald-700">Sent to {send.data.recipients} pharmacies.</p>}
        </form>
      </Card>
      <Card title="Sent">
        {h.data?.length === 0 ? <Empty>Nothing sent yet.</Empty> : (
          <ul className="divide-y divide-gray-100 text-sm">{h.data?.map((a: any, i: number) => (
            <li key={i} className="py-2"><p className="font-semibold">{a.title}</p><p className="text-xs text-gray-500">{fmt(a.created_at)} · {a.recipients} pharmacies{a.filters?.district ? ` · ${a.filters.district}` : ''}{a.filters?.only_overdue ? ' · overdue only' : ''}</p></li>))}</ul>)}
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ audit log
export function AdminAudit() {
  const [sp] = useSearchParams()
  const tenant = sp.get('tenant')
  const [action, setAction] = useState('')
  const [offset, setOffset] = useState(0)
  const l = useQuery({ queryKey: ['audit', tenant, action, offset], queryFn: () => api.get(`/api/v1/admin/audit-logs?limit=100&offset=${offset}${tenant ? `&tenant_id=${tenant}` : ''}${action ? `&action=${action}` : ''}`) })
  return (
    <div className="space-y-4">
      <PageHeader title="Audit log" subtitle={tenant ? 'Filtered to one pharmacy.' : 'Every sensitive action on the platform.'}
        actions={<Button variant="secondary" disabled={!l.data?.length} onClick={() => downloadCsv('audit-log.csv', l.data.map((r: any) => ({ ...r, detail: JSON.stringify(r.detail) })))}><Download size={16} />Export</Button>} />
      <div className="flex flex-wrap gap-2">{[['', 'All'], ['tenant.', 'Pharmacy status'], ['verify.', 'Verification'], ['inventory.', 'Stock'], ['pharmacy.', 'Profile'], ['team.', 'Team'], ['auth.', 'Logins'], ['user.', 'Users'], ['announcement.', 'Announcements'], ['regulatory_config.', 'Rules']].map(([k, lbl]) => (
        <Button key={k} variant={action === k ? 'primary' : 'secondary'} onClick={() => { setAction(k); setOffset(0) }}>{lbl}</Button>))}</div>
      <Table head={['When', 'Action', 'Pharmacy', 'By', 'Details', 'IP']} empty={l.data?.length === 0 && <Empty>No entries.</Empty>}>
        {l.data?.map((r: any, i: number) => (
          <tr key={i}><td className="whitespace-nowrap p-3">{fmt(r.created_at)}</td><td className="p-3">{actionLabel(r.action)}<div className="font-mono text-xs text-gray-400">{r.action}</div></td>
            <td className="p-3">{r.tenant_id ? <Link className="text-accent" to={`/admin/tenants/${r.tenant_id}`}>{r.pharmacy ?? '—'}</Link> : '—'}</td><td className="p-3">{r.actor ?? 'system'}</td>
            <td className="max-w-xs truncate p-3 font-mono text-xs text-gray-500" title={JSON.stringify(r.detail)}>{Object.keys(r.detail ?? {}).length ? JSON.stringify(r.detail) : ''}</td><td className="p-3 font-mono text-xs">{r.ip_address ?? ''}</td></tr>))}
      </Table>
      <div className="flex gap-2"><Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 100))}>Newer</Button><Button variant="secondary" disabled={(l.data?.length ?? 0) < 100} onClick={() => setOffset(offset + 100)}>Older</Button></div>
    </div>
  )
}
