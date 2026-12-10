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
