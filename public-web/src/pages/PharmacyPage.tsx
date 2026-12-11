import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import {
  AlertTriangle, BadgeCheck, CheckCircle2, Clock, FileBadge, MapPin, MessageCircle, Phone, Pill, Search, ShieldAlert,
  UserRound,
} from 'lucide-react'
import { api, ApiError, type Freshness, type PublicPharmacy, type StockItem } from '../api'

const DAYS: [string, string][] = [['mon', 'Mon'], ['tue', 'Tue'], ['wed', 'Wed'], ['thu', 'Thu'], ['fri', 'Fri'], ['sat', 'Sat'], ['sun', 'Sun']]

export function fmtDate(iso: string | null, withTime = false) {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleString('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric',
    ...(withTime ? { hour: 'numeric', minute: '2-digit' } : {}),
    timeZone: 'Asia/Kolkata',
  })
}

function useDebounced<T>(v: T, ms = 250) {
  const [d, setD] = useState(v)
  useEffect(() => {
    const t = setTimeout(() => setD(v), ms)
    return () => clearTimeout(t)
  }, [v, ms])
  return d
}

export default function PharmacyPage() {
  const { slug = '' } = useParams()
  const ph = useQuery({ queryKey: ['pharmacy', slug], queryFn: () => api.pharmacy(slug) })

  useEffect(() => {
    if (ph.data) document.title = `${ph.data.name} - ${ph.data.address.locality ?? ''} | Dawayein`
  }, [ph.data])

  if (ph.isLoading) return <div className="p-8 text-center text-gray-500" role="status">Loading pharmacy…</div>
  if (ph.error) {
    const nf = ph.error instanceof ApiError && ph.error.status === 404
    return (
      <div className="mx-auto max-w-md p-8 text-center">
        <ShieldAlert className="mx-auto mb-3 text-gray-400" size={40} aria-hidden />
        <h1 className="text-xl font-semibold">{nf ? 'Pharmacy not found' : 'Could not load this page'}</h1>
        <p className="mt-2 text-gray-600">{nf ? 'Check the web address or scan the QR code again.' : 'Please check your internet connection and try again.'}</p>
      </div>
    )
  }
  const p = ph.data!
  return (
    <div className="min-h-screen bg-gray-50" style={themeVars(p.theme)}>
      {p.is_demo && (
        <div className="bg-amber-100 px-4 py-2 text-center text-sm font-medium text-amber-900" role="note">
          DEMO PAGE: sample data for demonstration. The licence and pharmacist numbers are not real.
        </div>
      )}
      <Header p={p} />
      <main className="mx-auto max-w-3xl space-y-4 px-4 pb-16 pt-4">
        <FreshnessBanner f={p.stock.freshness} published={p.stock.last_published_at} />
        <div className="grid gap-4 sm:grid-cols-2">
          <LicenceCard p={p} />
          <PharmacistCard p={p} />
        </div>
        <Catalogue slug={slug} p={p} />
        <Hours hours={p.business_hours} />
        <p className="px-1 text-xs leading-relaxed text-gray-500">{p.disclaimer}</p>
        <p className="px-1 text-xs text-gray-400">Powered by Dawayein · {p.url.replace('https://', '')}</p>
      </main>
    </div>
  )
}

/** Premium pharmacies pick their own colours. Tailwind v4 reads --color-* at runtime, so overriding them is enough. */
function themeVars(t: PublicPharmacy['theme']): React.CSSProperties | undefined {
  if (!t) return undefined
  return {
    '--color-brand': t.primary,
    '--color-brand-dark': `color-mix(in srgb, ${t.primary} 75%, black)`,
    '--color-brand-soft': `color-mix(in srgb, ${t.primary} 12%, white)`,
    ...(t.accent ? { '--color-accent': t.accent, '--color-accent-soft': `color-mix(in srgb, ${t.accent} 12%, white)` } : {}),
  } as React.CSSProperties
}

function Header({ p }: { p: PublicPharmacy }) {
  const addr = [p.address.line].filter(Boolean).join(', ')
  const maps = p.geo
    ? `https://www.google.com/maps/dir/?api=1&destination=${p.geo.lat},${p.geo.lng}`
    : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(p.name + ' ' + addr)}`
  const wa = p.whatsapp ? `https://wa.me/91${p.whatsapp}?text=${encodeURIComponent(`Hello ${p.name}, is this medicine available?`)}` : null
  return (
    <header className="bg-brand text-white"
      style={p.theme?.header_style === 'gradient' ? { backgroundImage: 'linear-gradient(135deg, var(--color-brand), var(--color-accent))' } : undefined}>
      <div className="mx-auto max-w-3xl px-4 pb-5 pt-6">
        <div className="flex items-center gap-3">
          {p.logo_url ? (
            <img src={p.logo_url} alt="" className="h-14 w-14 rounded-xl bg-white object-cover" width={56} height={56} />
          ) : (
            <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-white/15" aria-hidden><Pill /></div>
          )}
          <div className="min-w-0">
            <h1 className="text-2xl font-bold leading-tight">{p.name}</h1>
            <p className="flex items-start gap-1 text-sm text-white/85"><MapPin size={15} className="mt-0.5 shrink-0" aria-hidden />{addr}</p>
          </div>
        </div>
        {p.theme?.banner_text && <p className="mt-3 rounded-lg bg-white/15 px-3 py-2 text-sm font-medium">{p.theme.banner_text}</p>}
        <nav className="no-print mt-4 grid grid-cols-3 gap-2" aria-label="Contact pharmacy">
          {p.phone && <Action href={`tel:+91${p.phone}`} icon={<Phone size={18} />} label="Call" />}
          {wa && <Action href={wa} icon={<MessageCircle size={18} />} label="WhatsApp" />}
          <Action href={maps} icon={<MapPin size={18} />} label="Directions" />
        </nav>
      </div>
    </header>
  )
}

function Action({ href, icon, label }: { href: string; icon: React.ReactNode; label: string }) {
  return (
    <a href={href} target={href.startsWith('http') ? '_blank' : undefined} rel="noopener noreferrer"
      className="flex min-h-12 items-center justify-center gap-2 rounded-xl bg-white font-semibold text-brand-dark active:scale-[.98]">
      <span aria-hidden>{icon}</span>{label}
    </a>
  )
}

function FreshnessBanner({ f, published }: { f: Freshness; published: string | null }) {
  const map = {
    current: { cls: 'border-emerald-200 bg-emerald-50 text-emerald-900', icon: <CheckCircle2 size={20} />, title: 'Stock list is up to date' },
    due: { cls: 'border-sky-200 bg-sky-50 text-sky-900', icon: <Clock size={20} />, title: 'Weekly stock update due soon' },
    overdue: { cls: 'border-red-200 bg-red-50 text-red-900', icon: <AlertTriangle size={20} />, title: `Stock list is out of date${f.overdue_by_days ? ` (overdue by ${f.overdue_by_days} day${f.overdue_by_days > 1 ? 's' : ''})` : ''}` },
    never: { cls: 'border-gray-200 bg-white text-gray-800', icon: <AlertTriangle size={20} />, title: 'No stock list has been published yet' },
  }[f.status]
  return (
    <section className={`flex gap-3 rounded-2xl border p-4 ${map.cls}`} aria-live="polite">
      <span className="mt-0.5" aria-hidden>{map.icon}</span>
      <div>
        <p className="font-semibold">{map.title}</p>
        {published && (
          <p className="text-sm">
            Last published by the pharmacy on <strong>{fmtDate(published, true)}</strong>. Updates are expected every {f.interval_days} days.
            {f.status === 'overdue' && ' Availability may have changed. Please call before visiting.'}
          </p>
        )}
      </div>
    </section>
  )
}

function Status({ s, label }: { s: string; label?: string }) {
  if (s === 'verified')
    return <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800"><BadgeCheck size={13} aria-hidden />{label ?? 'Verified by Dawayein'}</span>
  return <span className="inline-flex rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-600">Not independently verified</span>
}

function Card({ title, icon, children }: { title: string; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-4">
      <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-gray-500"><span aria-hidden>{icon}</span>{title}</h2>
      {children}
    </section>
  )
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-3 border-b border-gray-100 py-1.5 last:border-0">
      <dt className="text-sm text-gray-500">{k}</dt>
      <dd className="text-right text-sm font-medium">{v || '—'}</dd>
    </div>
  )
}

function LicenceCard({ p }: { p: PublicPharmacy }) {
  return (
    <Card title="Drug licence" icon={<FileBadge size={16} />}>
      <dl>
        <Row k="Licence no." v={<span className="font-mono">{p.licence?.number}</span>} />
        {p.licence?.form && <Row k="Form" v={p.licence.form} />}
        <Row k="Licence holder" v={p.licence_holder_name} />
        <Row k="Holder address" v={p.licence_holder_address} />
        <Row k="Licensed premises" v={p.address.line} />
        {p.licence?.valid_until && <Row k="Valid until" v={fmtDate(p.licence.valid_until)} />}
        {p.gstin && <Row k="GSTIN" v={p.gstin} />}
      </dl>
      <div className="mt-2"><Status s={p.licence?.verification_status ?? 'unverified'} /></div>
    </Card>
  )
}

function PharmacistCard({ p }: { p: PublicPharmacy }) {
  const ph = p.pharmacists[0]
  return (
    <Card title="Registered pharmacist" icon={<UserRound size={16} />}>
      {!ph ? (
        <p className="text-sm text-gray-500">Pharmacist details not provided.</p>
      ) : (
        <div className="flex gap-3">
          {ph.photo_url ? (
            <img src={ph.photo_url} alt={`Photo of ${ph.name}`} className="h-20 w-16 rounded-lg object-cover" width={64} height={80} loading="lazy" />
          ) : (
            <div className="flex h-20 w-16 shrink-0 items-center justify-center rounded-lg bg-gray-100 text-center text-[10px] text-gray-400">Photo not uploaded</div>
          )}
          <dl className="min-w-0 flex-1">
            <Row k="Name" v={ph.name} />
            <Row k="Reg. no." v={<span className="font-mono">{ph.registration_number}</span>} />
            <Row k="Council" v={ph.pharmacy_council} />
            {ph.qualification && <Row k="Qualification" v={ph.qualification} />}
            <div className="mt-2"><Status s={ph.verification_status} /></div>
          </dl>
        </div>
      )}
    </Card>
  )
}

const AV: Record<StockItem['availability'], { label: string; cls: string }> = {
  available: { label: 'Available', cls: 'bg-emerald-100 text-emerald-800' },
  low_stock: { label: 'Limited stock', cls: 'bg-amber-100 text-amber-800' },
  out_of_stock: { label: 'Out of stock', cls: 'bg-gray-200 text-gray-700' },
}

function Catalogue({ slug, p }: { slug: string; p: PublicPharmacy }) {
  const [q, setQ] = useState('')
  const [availability, setAvailability] = useState('')
  const [manufacturer, setManufacturer] = useState('')
  const [page, setPage] = useState(1)
  const dq = useDebounced(q)
  useEffect(() => setPage(1), [dq, availability, manufacturer])
  const stock = useQuery({
    queryKey: ['stock', slug, dq, availability, manufacturer, page],
    queryFn: () => api.stock(slug, { q: dq, availability, manufacturer, page }),
    placeholderData: keepPreviousData,
  })
  const d = stock.data
  // Prices are switched off platform-wide for now (regulatory config); the API also blanks them when off.
  const showPrices = !!(d?.show_prices ?? p.prices_shown?.length)
  const showPtr = showPrices && p.category === 'hospital'
  return (
    <section className="rounded-2xl border border-gray-200 bg-white" aria-labelledby="stock-h">
      <div className="border-b border-gray-100 p-4">
        <div className="flex items-baseline justify-between gap-2">
          <h2 id="stock-h" className="text-lg font-bold">Medicine stock</h2>
          <span className="text-xs text-gray-500">{p.stock.available_count} of {p.stock.item_count} available · v{p.stock.version ?? 0}</span>
        </div>
        <div className="relative mt-3">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={18} aria-hidden />
          <label htmlFor="q" className="sr-only">Search medicines</label>
          <input id="q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by medicine, brand or salt (e.g. paracetamol)"
            className="min-h-12 w-full rounded-xl border border-gray-300 pl-10 pr-3" />
        </div>
        <div className="mt-2 grid grid-cols-2 gap-2">
          <label className="sr-only" htmlFor="av">Availability</label>
          <select id="av" value={availability} onChange={(e) => setAvailability(e.target.value)} className="min-h-11 rounded-xl border border-gray-300 bg-white px-2 text-sm">
            <option value="">All availability</option>
            <option value="in_stock">In stock</option>
            <option value="out_of_stock">Out of stock</option>
          </select>
          <label className="sr-only" htmlFor="mf">Manufacturer</label>
          <select id="mf" value={manufacturer} onChange={(e) => setManufacturer(e.target.value)} className="min-h-11 rounded-xl border border-gray-300 bg-white px-2 text-sm">
            <option value="">All manufacturers</option>
            {d?.manufacturers.map((m) => <option key={m}>{m}</option>)}
          </select>
        </div>
      </div>
      {!d?.publication ? (
        <p className="p-6 text-center text-gray-500">The pharmacy has not published a stock list yet.</p>
      ) : d.items.length === 0 ? (
        <p className="p-6 text-center text-gray-500">No medicines match your search. Call the pharmacy to ask.</p>
      ) : (
        <ul className={`divide-y divide-gray-100 ${stock.isFetching ? 'opacity-60' : ''}`}>
          {d.items.map((i, idx) => (
            <li key={i.name + idx} className="flex items-start justify-between gap-3 p-4">
              <div className="min-w-0">
                <p className="font-semibold">{i.name} {i.strength && !i.name.includes(i.strength.split(' ')[0]) && <span className="font-normal text-gray-500">{i.strength}</span>}</p>
                <p className="text-sm text-gray-600">{i.composition || i.generic_name}</p>
                <p className="mt-0.5 text-xs text-gray-500">{[i.dosage_form, i.pack_size, i.manufacturer].filter(Boolean).join(' · ')}</p>
              </div>
              <div className="shrink-0 text-right">
                <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${AV[i.availability].cls}`}>{AV[i.availability].label}</span>
                {showPrices && i.mrp && <p className="mt-1 text-sm font-semibold">MRP ₹{i.mrp}</p>}
                {showPtr && i.ptr && <p className="text-xs text-gray-500">PTR ₹{i.ptr}</p>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {d && d.total > d.page_size && (
        <div className="flex items-center justify-between border-t border-gray-100 p-3 text-sm">
          <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="min-h-11 rounded-lg px-4 font-medium text-accent disabled:text-gray-300">Previous</button>
          <span className="text-gray-500">Page {page} of {Math.ceil(d.total / d.page_size)}</span>
          <button disabled={page * d.page_size >= d.total} onClick={() => setPage(page + 1)} className="min-h-11 rounded-lg px-4 font-medium text-accent disabled:text-gray-300">Next</button>
        </div>
      )}
      {d?.publication && (
        <p className="border-t border-gray-100 px-4 py-3 text-xs text-gray-500">
          Stock as published on {fmtDate(d.publication.published_at, true)}.
          {showPrices ? ' Prices shown are MRP as entered by the pharmacy; check the pack.' : ' Please ask the pharmacy for prices.'}
        </p>
      )}
    </section>
  )
}

function Hours({ hours }: { hours: Record<string, string> | null }) {
  if (!hours) return null
  return (
    <Card title="Business hours" icon={<Clock size={16} />}>
      <dl className="grid grid-cols-2 gap-x-6 sm:grid-cols-4">
        {DAYS.map(([k, l]) => <Row key={k} k={l} v={hours[k] ? hours[k].replace('-', ' – ') : 'Closed'} />)}
      </dl>
    </Card>
  )
}
