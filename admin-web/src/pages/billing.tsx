import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Copy, ExternalLink, Palette } from 'lucide-react'
import { api, fmt } from '../api'
import { Badge, Button, Card, ErrorBox, Field, Stat } from '../ui'

type Plan = { code: string; name: string; price_inr: number; period: string; tagline: string; highlights: string[] }
type Checkout = { kind: string; amount_inr: string; upi_id: string | null; payee_name: string; upi_link: string | null; bank_details: string | null; reference_note: string; instructions: string }
type Payment = { id: string; plan: string; amount_inr: number; status: string; reference: string | null; admin_note: string | null; created_at: string; paid_at: string | null; period_start: string | null; period_end: string | null; checkout?: Checkout | null; pharmacy?: string; slug?: string }

const STATUS_TONE: Record<string, 'gray' | 'green' | 'red' | 'amber' | 'blue'> = { created: 'gray', pending: 'amber', paid: 'green', failed: 'red', cancelled: 'gray' }
const STATUS_LABEL: Record<string, string> = { created: 'Awaiting payment', pending: 'Being verified', paid: 'Paid', failed: 'Not confirmed', cancelled: 'Cancelled' }
const STATE_LABEL: Record<string, string> = { active: 'Active', trial: 'Free trial', expired: 'Expired', none: 'No plan' }
const inr = (n: number) => `₹${n.toLocaleString('en-IN')}`

// ------------------------------------------------------------------ owner: plan and payment
export function Billing() {
  const qc = useQueryClient()
  const [params] = useSearchParams()
  const b = useQuery({ queryKey: ['billing'], queryFn: () => api.get('/api/v1/billing/me') })
  const start = useMutation({
    mutationFn: (plan: string) => api.post('/api/v1/billing/checkout', { plan }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['billing'] }),
  })
  const wanted = params.get('plan')
  if (!b.data) return <ErrorBox error={b.error} />
  const x = b.data
  const open: Payment | undefined = x.payments.find((p: Payment) => p.status === 'created' || p.status === 'pending')
  const current = x.state === 'active' ? x.subscribed_plan : null
  return (
    <div className="max-w-5xl space-y-6">
      <h1 className="text-2xl font-bold">Plan and payment</h1>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Current plan" value={x.plans.find((p: Plan) => p.code === x.effective_plan)?.name ?? x.effective_plan} />
        <Stat label="Status" value={STATE_LABEL[x.state] ?? x.state} tone={x.state === 'active' ? 'green' : x.state === 'expired' ? 'red' : 'amber'} />
        <Stat label="Valid until" value={x.current_period_end ? fmt(x.current_period_end, false) : '—'} />
        <Stat label="Stock updates" value={x.features.stock_update === 'daily' ? 'Daily' : 'Weekly'} tone="blue" />
      </div>
      {x.next_publish_allowed_at && (
        <p className="rounded-lg border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900">
          Your next stock update can be published from <strong>{fmt(x.next_publish_allowed_at)}</strong>.
          {x.features.stock_update === 'weekly' && ' Premium allows daily updates.'}
        </p>
      )}

      {open ? (
        <PayNow payment={open} />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {x.plans.map((p: Plan) => (
            <section key={p.code} className={`flex flex-col rounded-xl border bg-white p-5 ${wanted === p.code || (!wanted && p.code === 'premium') ? 'border-brand ring-2 ring-brand/20' : 'border-gray-200'}`}>
              <div className="flex items-baseline justify-between">
                <h2 className="text-lg font-bold">{p.name}</h2>
                {current === p.code && <Badge tone="green">Your plan</Badge>}
              </div>
              <p className="text-sm text-gray-600">{p.tagline}</p>
              <p className="mt-3"><span className="text-3xl font-bold">{inr(p.price_inr)}</span><span className="text-gray-500"> / {p.period}</span></p>
              <ul className="mt-4 flex-1 space-y-1.5">
                {p.highlights.map((h) => <li key={h} className="flex gap-2 text-sm"><Check size={17} className="shrink-0 text-brand" aria-hidden />{h}</li>)}
              </ul>
              <Button className="mt-5" variant={p.code === 'premium' ? 'primary' : 'secondary'} disabled={start.isPending} onClick={() => start.mutate(p.code)}>
                {current === p.code ? `Renew ${p.name} for another year` : `Get ${p.name}`}
              </Button>
            </section>
          ))}
        </div>
      )}
      <ErrorBox error={start.error} />

      {x.features.custom_theme ? <ThemeEditor /> : (
        <Card title={<span className="flex items-center gap-2"><Palette size={18} aria-hidden />Custom theme</span>}>
          <p className="text-sm text-gray-600">Choose your own colours and a banner line for your public page with the Premium plan.</p>
        </Card>
      )}

      <Card title="Payment history">
        {x.payments.length === 0 ? <p className="text-sm text-gray-500">No payments yet.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-gray-500"><th className="py-2">Date</th><th>Plan</th><th>Amount</th><th>Reference</th><th>Status</th><th>Period</th></tr></thead>
              <tbody>
                {x.payments.map((p: Payment) => (
                  <tr key={p.id} className="border-t border-gray-100">
                    <td className="py-2">{fmt(p.created_at, false)}</td>
                    <td className="capitalize">{p.plan}</td>
                    <td>{inr(p.amount_inr)}</td>
                    <td className="font-mono text-xs">{p.reference ?? '—'}</td>
                    <td><Badge tone={STATUS_TONE[p.status]}>{STATUS_LABEL[p.status] ?? p.status}</Badge>{p.admin_note && <p className="text-xs text-gray-500">{p.admin_note}</p>}</td>
                    <td>{p.period_start ? `${fmt(p.period_start, false)} – ${fmt(p.period_end, false)}` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}

function PayNow({ payment }: { payment: Payment }) {
  const qc = useQueryClient()
  const [ref, setRef] = useState(payment.reference ?? '')
  const c = payment.checkout
  const submit = useMutation({
    mutationFn: () => api.post(`/api/v1/billing/payments/${payment.id}/reference`, { reference: ref }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['billing'] }),
  })
  const cancel = useMutation({
    mutationFn: () => api.post(`/api/v1/billing/payments/${payment.id}/cancel`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['billing'] }),
  })
  return (
    <Card title={`Pay ${inr(payment.amount_inr)} for ${payment.plan === 'premium' ? 'Premium' : 'Base'} (1 year)`}
      actions={<Button variant="ghost" onClick={() => cancel.mutate()} disabled={cancel.isPending}>Choose another plan</Button>}>
      {payment.status === 'pending' ? (
        <p className="text-sm">
          Thank you. We received your reference <span className="font-mono font-semibold">{payment.reference}</span> and are matching it with our bank statement.
          Your plan starts as soon as it is confirmed. You will get a notification.
        </p>
      ) : c && (
        <div className="grid gap-5 md:grid-cols-2">
          <div className="space-y-2 text-sm">
            <p>{c.instructions}</p>
            {c.upi_id && <p>UPI ID: <Copyable text={c.upi_id} /></p>}
            <p>Payee: <strong>{c.payee_name}</strong></p>
            <p>Amount: <strong>₹{c.amount_inr}</strong></p>
            <p>Note / remarks: <Copyable text={c.reference_note} /></p>
            {c.bank_details && <p className="whitespace-pre-line rounded-lg bg-gray-50 p-2">{c.bank_details}</p>}
            {c.upi_link && (
              <a href={c.upi_link} className="inline-flex items-center gap-1 font-semibold text-accent md:hidden">Pay with a UPI app <ExternalLink size={14} /></a>
            )}
            {!c.upi_id && !c.bank_details && <p className="text-amber-800">Payment details are being set up. Please contact Dawayein support to pay.</p>}
          </div>
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); submit.mutate() }}>
            <Field label="UTR / transaction reference" value={ref} onChange={(e) => setRef(e.target.value)} required minLength={6} maxLength={60}
              hint="The 12-digit number shown in your UPI app or bank SMS after paying" />
            <ErrorBox error={submit.error} />
            <Button disabled={submit.isPending || ref.trim().length < 6}>I have paid</Button>
          </form>
        </div>
      )}
      <ErrorBox error={cancel.error} />
    </Card>
  )
}

function Copyable({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  return (
    <button type="button" className="inline-flex items-center gap-1 font-mono font-semibold text-accent"
      onClick={() => { navigator.clipboard?.writeText(text); setDone(true); setTimeout(() => setDone(false), 1500) }}>
      {text} {done ? <Check size={14} aria-label="Copied" /> : <Copy size={14} aria-label="Copy" />}
    </button>
  )
}

type Theme = { primary: string; accent: string | null; header_style: 'solid' | 'gradient'; banner_text: string | null }
const DEFAULT_THEME: Theme = { primary: '#0f7b5f', accent: '#1d4ed8', header_style: 'solid', banner_text: '' }

function ThemeEditor() {
  const qc = useQueryClient()
  const me = useQuery({ queryKey: ['me'], queryFn: () => api.get('/api/v1/pharmacies/me') })
  const [t, setT] = useState<Theme>(DEFAULT_THEME)
  useEffect(() => { if (me.data?.theme) setT({ ...DEFAULT_THEME, ...me.data.theme }) }, [me.data])
  const save = useMutation({
    mutationFn: (body: Theme | null) => api.put('/api/v1/pharmacies/me/theme', body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['me'] }),
  })
  const header = t.header_style === 'gradient' ? `linear-gradient(135deg, ${t.primary}, ${t.accent ?? t.primary})` : t.primary
  return (
    <Card title={<span className="flex items-center gap-2"><Palette size={18} aria-hidden />Custom theme for your public page</span>}>
      <div className="grid gap-5 md:grid-cols-2">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate({ ...t, banner_text: t.banner_text || null }) }}>
          <div className="grid grid-cols-2 gap-3">
            <label className="text-sm font-medium text-gray-700">Main colour
              <input type="color" value={t.primary} onChange={(e) => setT({ ...t, primary: e.target.value })} className="mt-1 block h-10 w-full rounded-lg border border-gray-300" />
            </label>
            <label className="text-sm font-medium text-gray-700">Accent colour
              <input type="color" value={t.accent ?? '#1d4ed8'} onChange={(e) => setT({ ...t, accent: e.target.value })} className="mt-1 block h-10 w-full rounded-lg border border-gray-300" />
            </label>
          </div>
          <label className="block text-sm font-medium text-gray-700">Header style
            <select value={t.header_style} onChange={(e) => setT({ ...t, header_style: e.target.value as Theme['header_style'] })} className="mt-1 block min-h-10 w-full rounded-lg border border-gray-300 px-2">
              <option value="solid">Solid colour</option><option value="gradient">Gradient</option>
            </select>
          </label>
          <Field label="Banner line (optional)" value={t.banner_text ?? ''} maxLength={140} onChange={(e) => setT({ ...t, banner_text: e.target.value })}
            hint="For example: Open 24 hours · Free home delivery within 3 km" />
          <ErrorBox error={save.error} />
          <div className="flex gap-2">
            <Button disabled={save.isPending}>{save.isSuccess ? 'Saved' : 'Save theme'}</Button>
            <Button type="button" variant="secondary" onClick={() => { setT(DEFAULT_THEME); save.mutate(null) }}>Use default</Button>
          </div>
        </form>
        <div aria-label="Preview" className="overflow-hidden rounded-xl border border-gray-200">
          <div className="p-4 text-white" style={{ background: header }}>
            <p className="text-lg font-bold">{me.data?.name ?? 'Your pharmacy'}</p>
            <p className="text-sm opacity-85">{me.data?.address_line}</p>
            {t.banner_text && <p className="mt-2 rounded-lg bg-white/15 px-3 py-1.5 text-sm">{t.banner_text}</p>}
          </div>
          <div className="space-y-2 p-4 text-sm">
            <span className="inline-block rounded-full px-2 py-0.5 text-xs font-medium text-white" style={{ background: t.primary }}>Available</span>
            <p style={{ color: t.accent ?? undefined }} className="font-semibold">Search medicines</p>
          </div>
        </div>
      </div>
    </Card>
  )
}

// ------------------------------------------------------------------ admin: payments
export function AdminPayments() {
  const qc = useQueryClient()
  const [status, setStatus] = useState('pending')
  const d = useQuery({ queryKey: ['admin-payments', status], queryFn: () => api.get(`/api/v1/admin/payments${status ? `?status=${status}` : ''}`) })
  const act = useMutation({
    mutationFn: ({ id, action, note }: { id: string; action: 'mark-paid' | 'reject'; note?: string }) =>
      api.post(`/api/v1/admin/payments/${id}/${action}`, { note: note || null }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-payments'] }),
  })
  const rev = d.data?.revenue ?? {}
  const total = Object.values(rev).reduce((s: number, r: any) => s + r.amount_inr, 0)
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Payments</h1>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Awaiting review" value={d.data?.awaiting_review ?? '—'} tone="amber" />
        <Stat label="Base plans sold" value={rev.base?.count ?? 0} />
        <Stat label="Premium plans sold" value={rev.premium?.count ?? 0} tone="blue" />
        <Stat label="Revenue confirmed" value={inr(total as number)} tone="green" />
      </div>
      <Card title="Payments" actions={
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="rounded-lg border border-gray-300 p-1.5 text-sm" aria-label="Filter by status">
          <option value="pending">Being verified</option><option value="created">Awaiting payment</option><option value="paid">Paid</option>
          <option value="failed">Not confirmed</option><option value="cancelled">Cancelled</option><option value="">All</option>
        </select>}>
        <ErrorBox error={d.error || act.error} />
        {d.data?.items.length === 0 && <p className="text-sm text-gray-500">Nothing here.</p>}
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-gray-500"><th className="py-2">Pharmacy</th><th>Plan</th><th>Amount</th><th>UTR / reference</th><th>Created</th><th>Status</th><th /></tr></thead>
            <tbody>
              {d.data?.items.map((p: Payment) => (
                <tr key={p.id} className="border-t border-gray-100 align-top">
                  <td className="py-2"><p className="font-medium">{p.pharmacy}</p><p className="text-xs text-gray-500">{p.slug}</p></td>
                  <td className="capitalize">{p.plan}</td>
                  <td>{inr(p.amount_inr)}</td>
                  <td className="font-mono text-xs">{p.reference ?? '—'}</td>
                  <td>{fmt(p.created_at)}</td>
                  <td><Badge tone={STATUS_TONE[p.status]}>{STATUS_LABEL[p.status] ?? p.status}</Badge>{p.period_end && <p className="text-xs text-gray-500">until {fmt(p.period_end, false)}</p>}</td>
                  <td className="whitespace-nowrap text-right">
                    {(p.status === 'pending' || p.status === 'created') && (
                      <span className="inline-flex gap-1">
                        <Button className="min-h-8 px-3" disabled={act.isPending}
                          onClick={() => { if (confirm(`Confirm ${inr(p.amount_inr)} received from ${p.pharmacy}? This starts their ${p.plan} year.`)) act.mutate({ id: p.id, action: 'mark-paid' }) }}>Mark paid</Button>
                        <Button className="min-h-8 px-3" variant="secondary" disabled={act.isPending}
                          onClick={() => { const note = prompt('Reason shown to the pharmacy', 'We could not find this payment in our bank statement.'); if (note !== null) act.mutate({ id: p.id, action: 'reject', note }) }}>Reject</Button>
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}

// ------------------------------------------------------------------ admin: platform settings
export function AdminSettings() {
  const qc = useQueryClient()
  const s = useQuery({ queryKey: ['admin-settings'], queryFn: () => api.get('/api/v1/admin/settings') })
  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.patch('/api/v1/admin/settings', body),
    onSuccess: (data) => qc.setQueryData(['admin-settings'], data),
  })
  if (!s.data) return <ErrorBox error={s.error} />
  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-bold">Platform settings</h1>
      <Card title="Public pharmacy pages">
        <label className="flex items-start gap-3">
          <input type="checkbox" className="mt-1 h-5 w-5" checked={s.data.public_show_prices}
            onChange={(e) => save.mutate({ public_show_prices: e.target.checked })} disabled={save.isPending} />
          <span>
            <span className="block font-medium">Show medicine prices (MRP, and PTR for hospital pharmacies)</span>
            <span className="block text-sm text-gray-600">
              Off: prices are hidden on every public page and in the public API, including older stock lists. On: prices
              appear from each pharmacy's next stock publication. Each change is saved as a new regulatory config version.
            </span>
          </span>
        </label>
        <ErrorBox error={save.error} />
      </Card>
    </div>
  )
}
