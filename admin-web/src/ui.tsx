import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'

export function Button({ variant = 'primary', className = '', ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'danger' | 'ghost' }) {
  const v = {
    primary: 'bg-brand text-white hover:bg-brand-dark',
    secondary: 'border border-gray-300 bg-white text-gray-800 hover:bg-gray-50',
    danger: 'bg-red-600 text-white hover:bg-red-700',
    ghost: 'text-accent hover:bg-accent-soft',
  }[variant]
  return <button {...p} className={`inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold disabled:opacity-50 ${v} ${className}`} />
}

export function Field({ label, hint, error, ...p }: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string; error?: string }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-gray-700">{label}</span>
      <input {...p} className={`min-h-10 w-full rounded-lg border px-3 ${error ? 'border-red-500' : 'border-gray-300'}`} />
      {hint && !error && <span className="mt-1 block text-xs text-gray-500">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-red-600">{error}</span>}
    </label>
  )
}

export function Card({ title, actions, children, className = '' }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-gray-200 bg-white ${className}`}>
      {(title || actions) && (
        <div className="flex items-center justify-between gap-2 border-b border-gray-100 px-4 py-3">
          <h2 className="font-semibold">{title}</h2>
          <div className="flex gap-2">{actions}</div>
        </div>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}

export function Stat({ label, value, tone = 'gray' }: { label: string; value: ReactNode; tone?: 'gray' | 'green' | 'red' | 'amber' | 'blue' }) {
  const c = { gray: 'text-gray-900', green: 'text-emerald-700', red: 'text-red-700', amber: 'text-amber-700', blue: 'text-accent' }[tone]
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</p>
      <p className={`mt-1 text-2xl font-bold ${c}`}>{value}</p>
    </div>
  )
}

export function Badge({ children, tone = 'gray' }: { children: ReactNode; tone?: 'gray' | 'green' | 'red' | 'amber' | 'blue' }) {
  const c = { gray: 'bg-gray-100 text-gray-700', green: 'bg-emerald-100 text-emerald-800', red: 'bg-red-100 text-red-800', amber: 'bg-amber-100 text-amber-800', blue: 'bg-accent-soft text-accent' }[tone]
  return <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${c}`}>{children}</span>
}

export const freshTone = (s: string) => ({ current: 'green', due: 'blue', overdue: 'red', never: 'amber' } as const)[s as 'current'] ?? 'gray'
export const stockTone = (s: string) => ({ available: 'green', low_stock: 'amber', out_of_stock: 'gray' } as const)[s as 'available'] ?? 'gray'

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null
  const e = error as any
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      {e.message ?? 'Something went wrong'}
      {e.body?.issues && <ul className="mt-1 list-disc pl-5">{e.body.issues.map((i: any) => <li key={i.code}>{i.message}</li>)}</ul>}
      {e.body?.fields && <ul className="mt-1 list-disc pl-5">{e.body.fields.map((f: any) => <li key={f.field}>{f.field}: {f.message}</li>)}</ul>}
    </div>
  )
}

/** Single-series weekly bar chart. Thin rounded bars, recessive axis, hover tooltip on every bar. */
export function WeeklyBars({ data, label, valueKey = 'count', height = 120 }: { data: { week: string; [k: string]: any }[]; label: string; valueKey?: string; height?: number }) {
  const max = Math.max(1, ...data.map((d) => Number(d[valueKey]) || 0))
  const wk = (w: string) => new Date(w).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
  return (
    <figure aria-label={label}>
      <div className="flex items-end gap-0.5 border-b border-gray-200" style={{ height }}>
        {data.map((d) => {
          const v = Number(d[valueKey]) || 0
          return (
            <div key={d.week} className="group relative flex h-full flex-1 items-end justify-center">
              <div className="w-full max-w-6 rounded-t bg-brand transition-opacity group-hover:opacity-80" style={{ height: `${(v / max) * 100}%`, minHeight: v ? 2 : 0 }} />
              <div role="tooltip" className="pointer-events-none absolute bottom-full z-10 mb-1 hidden whitespace-nowrap rounded bg-gray-900 px-2 py-1 text-xs text-white group-hover:block">
                Week of {wk(d.week)}: <strong>{v}</strong>
              </div>
            </div>
          )
        })}
      </div>
      <figcaption className="mt-1 flex justify-between text-xs text-gray-500"><span>{data[0] && wk(data[0].week)}</span><span>{label}</span><span>This week</span></figcaption>
      <table className="sr-only"><caption>{label}</caption><tbody>{data.map((d) => <tr key={d.week}><td>{d.week}</td><td>{d[valueKey]}</td></tr>)}</tbody></table>
    </figure>
  )
}

/** Horizontal bar list for a small breakdown (top N). Values in text ink, bars carry magnitude only. */
export function BarList({ rows }: { rows: { label: string; count: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.count))
  if (!rows.length) return <Empty>No data yet.</Empty>
  return (
    <ul className="space-y-2 text-sm">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="flex justify-between"><span className="truncate pr-2">{r.label}</span><span className="font-semibold tabular-nums">{r.count}</span></div>
          <div className="mt-1 h-1.5 rounded-full bg-gray-100"><div className="h-1.5 rounded-full bg-brand" style={{ width: `${(r.count / max) * 100}%` }} /></div>
        </li>
      ))}
    </ul>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-gray-500">{children}</p>
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><h1 className="text-2xl font-bold">{title}</h1>{subtitle && <p className="mt-1 text-sm text-gray-600">{subtitle}</p>}</div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: [T, string][]; value: T; onChange: (t: T) => void }) {
  return (
    <div role="tablist" className="flex flex-wrap gap-1 border-b border-gray-200">
      {tabs.map(([k, l]) => (
        <button key={k} role="tab" aria-selected={value === k} onClick={() => onChange(k)}
          className={`-mb-px border-b-2 px-3 py-2 text-sm ${value === k ? 'border-brand font-semibold text-brand-dark' : 'border-transparent text-gray-600 hover:text-gray-900'}`}>{l}</button>
      ))}
    </div>
  )
}

export function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  if (total <= size) return null
  return (
    <div className="flex items-center gap-3 text-sm">
      <Button variant="secondary" disabled={page === 1} onClick={() => onPage(page - 1)}>Previous</Button>
      <span>Page {page} of {Math.ceil(total / size)} · {total} total</span>
      <Button variant="secondary" disabled={page * size >= total} onClick={() => onPage(page + 1)}>Next</Button>
    </div>
  )
}

export function Table({ head, children, empty }: { head: ReactNode[]; children: ReactNode; empty?: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white">
      <table className="w-full text-sm">
        <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500"><tr>{head.map((h, i) => <th key={i} className="p-3">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-gray-100">{children}</tbody>
      </table>
      {empty}
    </div>
  )
}

const ACTION_LABEL: Record<string, string> = {
  'tenant.created': 'Registered pharmacy', 'tenant.status_changed': 'Changed pharmacy status', 'pharmacy.updated': 'Edited profile',
  'licence.updated': 'Updated licence', 'inventory.created': 'Added medicine', 'inventory.updated': 'Edited medicine', 'inventory.deleted': 'Removed medicine',
  'inventory.import_applied': 'Applied bulk upload', 'pharmacist.added': 'Added pharmacist', 'auth.login_password': 'Logged in', 'auth.login_otp': 'Logged in', 'auth.login_pin': 'Logged in (PIN)', 'auth.password_changed': 'Changed password', 'team.added': 'Added team member', 'team.removed': 'Removed team member',
  'document.uploaded': 'Uploaded document', 'document.viewed': 'Viewed document', 'announcement.sent': 'Sent announcement', 'user.updated': 'Updated user',
  'regulatory_config.updated': 'Changed regulatory config', 'subscription.updated': 'Changed subscription',
}
export const actionLabel = (a: string) => ACTION_LABEL[a] ?? (a.startsWith('verify.') ? `Verification: ${a.slice(7)}` : a.replace(/[._]/g, ' '))

const RULE_STATUS: Record<string, { label: string; tone: 'green' | 'red' | 'amber' | 'blue' | 'gray' }> = {
  met: { label: 'Met', tone: 'green' }, missing: { label: 'Missing', tone: 'red' }, warning: { label: 'Check', tone: 'amber' },
  manual: { label: 'Do it yourself', tone: 'blue' }, not_applicable: { label: 'Not applicable', tone: 'gray' },
}

/** Per-pharmacy FSDA rules checklist. Renders nothing while the checklist API is not deployed (404). */
export function RulesChecklist({ data, compact = false }: { data: any; compact?: boolean }) {
  if (!data?.rules) return null
  const rules = compact ? data.rules.filter((r: any) => r.status === 'missing' || r.status === 'warning') : data.rules
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2 text-sm">
        {(['met', 'missing', 'warning', 'manual'] as const).map((k) => <span key={k} className="inline-flex items-center gap-1"><Badge tone={RULE_STATUS[k].tone}>{RULE_STATUS[k].label}</Badge><span className="font-semibold tabular-nums">{data.summary?.[k] ?? 0}</span></span>)}
      </div>
      {compact && rules.length === 0 ? <p className="text-sm text-emerald-700">Every rule Dawayein can check is met.</p> : (
        <ul className="divide-y divide-gray-100 text-sm">
          {rules.map((r: any) => (
            <li key={r.id} className="flex items-start justify-between gap-3 py-2">
              <div><p>{r.text}</p>{r.details?.length > 0 && <ul className="mt-0.5 list-disc pl-5 text-xs text-gray-600">{r.details.map((d: string, i: number) => <li key={i}>{d}</li>)}</ul>}</div>
              <Badge tone={RULE_STATUS[r.status]?.tone ?? 'gray'}>{RULE_STATUS[r.status]?.label ?? r.status}</Badge>
            </li>))}
        </ul>)}
      {!compact && data.disclaimer && <p className="text-xs text-gray-500">{data.disclaimer}</p>}
    </div>
  )
}
