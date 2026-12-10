import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Pill } from 'lucide-react'
import { api, auth } from '../api'
import { Button, ErrorBox, Field } from '../ui'

export default function Login() {
  const nav = useNavigate()
  const [step, setStep] = useState<'mobile' | 'otp'>('mobile')
  const [mobile, setMobile] = useState('')
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [devOtp, setDevOtp] = useState<string | null>(null)
  const [err, setErr] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function sendOtp(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true); setErr(null)
    try {
      const r = await api.post('/api/v1/auth/register', { mobile, full_name: name || undefined })
      setDevOtp(r.dev_otp ?? null)
      setStep('otp')
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  async function verify(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true); setErr(null)
    try {
      const r = await api.post('/api/v1/auth/verify-otp', { mobile, code, platform: 'web', device_name: navigator.userAgent.slice(0, 100) })
      auth.set(r)
      nav(r.user.is_super_admin ? '/admin' : '/')
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50 p-4">
      <div className="w-full max-w-sm rounded-2xl border border-gray-200 bg-white p-6">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand text-white"><Pill aria-hidden /></div>
          <div><h1 className="text-xl font-bold">Dawayein</h1><p className="text-sm text-gray-500">Pharmacy dashboard</p></div>
        </div>
        {step === 'mobile' ? (
          <form onSubmit={sendOtp} className="space-y-4">
            <Field label="Mobile number" inputMode="numeric" autoComplete="tel" value={mobile} onChange={(e) => setMobile(e.target.value)} placeholder="10-digit mobile" required />
            <Field label="Your name (new users)" value={name} onChange={(e) => setName(e.target.value)} />
            <ErrorBox error={err} />
            <Button className="w-full" disabled={busy}>Send OTP</Button>
          </form>
        ) : (
          <form onSubmit={verify} className="space-y-4">
            <p className="text-sm text-gray-600">Enter the 6-digit code sent to <strong>{mobile}</strong>.</p>
            <Field label="OTP" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} required autoFocus />
            {devOtp && <p className="rounded bg-amber-50 p-2 text-xs text-amber-800">Development mode OTP: <strong>{devOtp}</strong></p>}
            <ErrorBox error={err} />
            <Button className="w-full" disabled={busy}>Verify and log in</Button>
            <Button type="button" variant="ghost" className="w-full" onClick={() => setStep('mobile')}>Change number</Button>
          </form>
        )}
      </div>
    </div>
  )
}
