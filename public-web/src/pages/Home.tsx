import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Pill, Search } from 'lucide-react'

export default function Home() {
  const [slug, setSlug] = useState('')
  return (
    <main className="mx-auto max-w-md px-5 py-16 text-center">
      <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand text-white">
        <Pill aria-hidden />
      </div>
      <h1 className="text-2xl font-bold">Dawayein</h1>
      <p className="mt-2 text-gray-600">Pharmacy licence, pharmacist and weekly medicine stock for medical stores in Uttar Pradesh.</p>
      <form
        className="mt-8 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          // Pharmacy pages are server-rendered by the backend, so do a full page load.
          if (slug.trim()) window.location.assign('/' + encodeURIComponent(slug.trim().toLowerCase()))
        }}
      >
        <label className="sr-only" htmlFor="slug">Pharmacy web address</label>
        <input id="slug" value={slug} onChange={(e) => setSlug(e.target.value)} placeholder="e.g. sant-medical"
          className="min-h-12 flex-1 rounded-xl border border-gray-300 px-4" />
        <button className="flex min-h-12 items-center gap-2 rounded-xl bg-brand px-4 font-semibold text-white">
          <Search size={18} aria-hidden /> Open
        </button>
      </form>
      <p className="mt-6 text-sm text-gray-500">Scan the QR code at the pharmacy counter to open its page directly.</p>
      <p className="mt-10 text-sm text-gray-600">
        Own a medical store? <Link to="/pricing" className="font-semibold text-accent">See plans from ₹1,000 a year</Link>
      </p>
    </main>
  )
}
