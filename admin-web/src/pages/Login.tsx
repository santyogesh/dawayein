import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Pill } from 'lucide-react'
import { api, auth } from '../api'
import { Button, ErrorBox, Field } from '../ui'

type Mode = 'login' | 'register' | 'otp'

export default function Login() {
  const nav = useNavigate()
  const methods = useQuery({ queryKey: ['auth-methods'], queryFn: () => api.get('/api/v1/auth/methods'), staleTime: Infinity })
  const otpEnabled = methods.data?.methods.includes('otp')
  const [mode, setMode] = useState<Mode>('login')
  const [mobile, setMobile] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [otpSent, setOtpSent] = useState(false)
  const [devOtp, setDevOtp] = useState<string | null>(null)
  const [err, setErr] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const device = { platform: 'web', device_name: navigator.userAgent.slice(0, 100) }

  async function run(fn: () => Promise<void>) {
    setBusy(true); setErr(null)
    try { await fn() } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  function done(r: any) {
    auth.set(r)
    nav(r.user.is_super_admin ? '/admin' : '/')
  }
  const switchTo = (m: Mode) => { setMode(m); setErr(null) }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50 p-4">
      <div className="w-full max-w-sm rounded-2xl border border-gray-200 bg-white p-6">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand text-white"><Pill aria-hidden /></div>
          <div><h1 className="text-xl font-bold">Dawayein</h1><p className="text-sm text-gray-500">Pharmacy dashboard</p></div>
        </div>

        {mode === 'login' && (
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => done(await api.post('/api/v1/auth/login-password', { mobile, password, ...device }))) }}>
            <Field label="Mobile number" inputMode="numeric" autoComplete="username" value={mobile} onChange={(e) => setMobile(e.target.value)} placeholder="10-digit mobile" required />
            <Field label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            <ErrorBox error={err} />
            <Button className="w-full" disabled={busy}>Log in</Button>
            <Button type="button" variant="ghost" className="w-full" onClick={() => switchTo('register')}>New pharmacy? Create an account</Button>
            {otpEnabled && <Button type="button" variant="ghost" className="w-full" onClick={() => switchTo('otp')}>Log in with OTP instead</Button>}
          </form>
        )}

        {mode === 'register' && (
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => done(await api.post('/api/v1/auth/register-password', { mobile, full_name: name, password, ...device }))) }}>
            <Field label="Your name" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" required />
            <Field label="Mobile number" inputMode="numeric" autoComplete="username" value={mobile} onChange={(e) => setMobile(e.target.value)} required />
            <Field label="Choose a password" type="password" autoComplete="new-password" minLength={8} hint="At least 8 characters" value={password} onChange={(e) => setPassword(e.target.value)} required />
            <ErrorBox error={err} />
            <Button className="w-full" disabled={busy}>Create account</Button>
            <Button type="button" variant="ghost" className="w-full" onClick={() => switchTo('login')}>Already have an account? Log in</Button>
          </form>
        )}

        {mode === 'otp' && !otpSent && (
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => { const r = await api.post('/api/v1/auth/register', { mobile }); setDevOtp(r.dev_otp ?? null); setOtpSent(true) }) }}>
            <Field label="Mobile number" inputMode="numeric" value={mobile} onChange={(e) => setMobile(e.target.value)} required />
            <ErrorBox error={err} />
            <Button className="w-full" disabled={busy}>Send OTP</Button>
            <Button type="button" variant="ghost" className="w-full" onClick={() => switchTo('login')}>Use password</Button>
          </form>
        )}
        {mode === 'otp' && otpSent && (
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => done(await api.post('/api/v1/auth/verify-otp', { mobile, code, ...device }))) }}>
            <p className="text-sm text-gray-600">Enter the 6-digit code sent to <strong>{mobile}</strong>.</p>
            <Field label="OTP" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} required autoFocus />
            {devOtp && <p className="rounded bg-amber-50 p-2 text-xs text-amber-800">Development mode OTP: <strong>{devOtp}</strong></p>}
            <ErrorBox error={err} />
            <Button className="w-full" disabled={busy}>Verify and log in</Button>
            <Button type="button" variant="ghost" className="w-full" onClick={() => setOtpSent(false)}>Change number</Button>
          </form>
        )}
      </div>
    </div>
  )
}
