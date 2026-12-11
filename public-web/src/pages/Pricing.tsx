import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Check, Pill } from 'lucide-react'
import { api } from '../api'

const DASHBOARD = '/dashboard/'

export default function Pricing() {
  const plans = useQuery({ queryKey: ['plans'], queryFn: api.plans })
  useEffect(() => { document.title = 'Plans and pricing | Dawayein' }, [])
  return (
    <main className="mx-auto max-w-4xl px-5 py-12">
      <Link to="/" className="mb-8 inline-flex items-center gap-2 font-bold">
        <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand text-white"><Pill size={18} aria-hidden /></span>
        Dawayein
      </Link>
      <h1 className="text-3xl font-bold">Simple yearly plans</h1>
      <p className="mt-2 max-w-2xl text-gray-600">
        Put your licence, pharmacist and medicine stock online with a counter QR code, as the UP FSDA asks medical stores to do.
        Pay once a year. Prices include all updates.
      </p>
      {plans.isLoading && <p className="mt-8 text-gray-500" role="status">Loading plans…</p>}
      {plans.error && <p className="mt-8 text-red-700">Could not load plans. Please try again.</p>}
      <div className="mt-8 grid gap-4 md:grid-cols-2">
        {plans.data?.map((p) => (
          <section key={p.code} className={`flex flex-col rounded-2xl border bg-white p-6 ${p.code === 'premium' ? 'border-brand ring-2 ring-brand/20' : 'border-gray-200'}`}>
            <div className="flex items-baseline justify-between">
              <h2 className="text-xl font-bold">{p.name}</h2>
              {p.code === 'premium' && <span className="rounded-full bg-brand-soft px-2 py-0.5 text-xs font-semibold text-brand-dark">Most flexible</span>}
            </div>
            <p className="mt-1 text-sm text-gray-600">{p.tagline}</p>
            <p className="mt-4"><span className="text-4xl font-bold">₹{p.price_inr.toLocaleString('en-IN')}</span><span className="text-gray-500"> / {p.period}</span></p>
            <ul className="mt-5 flex-1 space-y-2">
              {p.highlights.map((h) => (
                <li key={h} className="flex gap-2 text-sm"><Check size={18} className="shrink-0 text-brand" aria-hidden />{h}</li>
              ))}
            </ul>
            <a href={`${DASHBOARD}billing?plan=${p.code}`}
              className={`mt-6 flex min-h-12 items-center justify-center rounded-xl font-semibold ${p.code === 'premium' ? 'bg-brand text-white' : 'border border-gray-300 text-gray-900'}`}>
              Choose {p.name}
            </a>
          </section>
        ))}
      </div>
      <p className="mt-6 text-sm text-gray-500">
        Payment is by UPI or bank transfer for now. Your plan starts once the payment is confirmed. Prices in Indian rupees.
      </p>
    </main>
  )
}
