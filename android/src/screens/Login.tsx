import { useState } from 'react'
import { KeyboardAvoidingView, ScrollView, Text, View } from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import { useQuery } from '@tanstack/react-query'
import { api, session } from '../api'
import { Btn, C, ErrorText, Input, s } from '../ui'

type Mode = 'password' | 'register' | 'pin' | 'otp'
const DEVICE = { platform: 'android', device_name: 'Android' }

export default function Login() {
  const methods = useQuery({ queryKey: ['auth-methods'], queryFn: () => api.get('/api/v1/auth/methods'), staleTime: Infinity })
  const otpEnabled = methods.data?.methods?.includes('otp')
  const [mode, setMode] = useState<Mode>('password')
  const [otpSent, setOtpSent] = useState(false)
  const [mobile, setMobile] = useState('')
  const [name, setName] = useState('')
  const [secret, setSecret] = useState('')
  const [devOtp, setDevOtp] = useState<string | null>(null)
  const [err, setErr] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const run = async (fn: () => Promise<void>) => { setBusy(true); setErr(null); try { await fn() } catch (e) { setErr(e) } finally { setBusy(false) } }
  const go = (m: Mode) => { setMode(m); setSecret(''); setErr(null); setOtpSent(false) }
  const mobileInput = <Input label="Mobile number" keyboardType="phone-pad" autoComplete="tel" value={mobile} onChangeText={setMobile} placeholder="10-digit mobile" maxLength={13} />

  return (
    <SafeAreaView style={s.screen}>
      <KeyboardAvoidingView behavior="height" style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={{ padding: 24, paddingTop: 48 }} keyboardShouldPersistTaps="handled">
          <View style={{ width: 64, height: 64, borderRadius: 18, backgroundColor: C.brand, marginBottom: 16 }} />
          <Text style={{ fontSize: 28, fontWeight: '800', color: C.text }}>Dawayein</Text>
          <Text style={[s.muted, { fontSize: 15, marginBottom: 28 }]}>Manage your medical store's website and weekly stock from your phone.</Text>

          {mode === 'password' && (
            <>
              {mobileInput}
              <Input label="Password" secureTextEntry autoComplete="password" value={secret} onChangeText={setSecret} />
              <ErrorText error={err} />
              <Btn title="Log in" loading={busy} onPress={() => run(async () => { await session.set(await api.post('/api/v1/auth/login-password', { mobile, password: secret, ...DEVICE })) })} />
              <Btn title="New pharmacy? Create account" variant="secondary" style={{ marginTop: 10 }} onPress={() => go('register')} />
              <Btn title="Log in with PIN" variant="secondary" style={{ marginTop: 10 }} onPress={() => go('pin')} />
              {otpEnabled && <Btn title="Log in with OTP" variant="secondary" style={{ marginTop: 10 }} onPress={() => go('otp')} />}
            </>
          )}

          {mode === 'register' && (
            <>
              <Input label="Your name" value={name} onChangeText={setName} autoComplete="name" />
              {mobileInput}
              <Input label="Choose a password (8+ characters)" secureTextEntry autoComplete="password-new" value={secret} onChangeText={setSecret} />
              <ErrorText error={err} />
              <Btn title="Create account" loading={busy} onPress={() => run(async () => { await session.set(await api.post('/api/v1/auth/register-password', { mobile, full_name: name, password: secret, ...DEVICE })) })} />
              <Btn title="Back to log in" variant="secondary" style={{ marginTop: 10 }} onPress={() => go('password')} />
            </>
          )}

          {mode === 'pin' && (
            <>
              {mobileInput}
              <Input label="PIN" keyboardType="number-pad" secureTextEntry value={secret} onChangeText={setSecret} maxLength={6} />
              <ErrorText error={err} />
              <Btn title="Log in" loading={busy} onPress={() => run(async () => { await session.set(await api.post('/api/v1/auth/login-pin', { mobile, pin: secret, ...DEVICE })) })} />
              <Btn title="Use password instead" variant="secondary" style={{ marginTop: 10 }} onPress={() => go('password')} />
            </>
          )}

          {mode === 'otp' && !otpSent && (
            <>
              {mobileInput}
              <ErrorText error={err} />
              <Btn title="Send OTP" loading={busy} onPress={() => run(async () => { const r = await api.post('/api/v1/auth/register', { mobile }); setDevOtp(r.dev_otp ?? null); setOtpSent(true) })} />
              <Btn title="Use password instead" variant="secondary" style={{ marginTop: 10 }} onPress={() => go('password')} />
            </>
          )}
          {mode === 'otp' && otpSent && (
            <>
              <Text style={{ marginBottom: 12, color: C.text }}>Enter the 6-digit code sent to {mobile}</Text>
              <Input label="OTP" keyboardType="number-pad" textContentType="oneTimeCode" autoComplete="sms-otp" value={secret} onChangeText={setSecret} maxLength={6} autoFocus />
              {devOtp ? <Text style={{ backgroundColor: C.amberSoft, color: C.amber, padding: 8, borderRadius: 8, marginBottom: 8 }}>Development OTP: {devOtp}</Text> : null}
              <ErrorText error={err} />
              <Btn title="Verify" loading={busy} onPress={() => run(async () => { await session.set(await api.post('/api/v1/auth/verify-otp', { mobile, code: secret, ...DEVICE })) })} />
              <Btn title="Change number" variant="secondary" style={{ marginTop: 10 }} onPress={() => setOtpSent(false)} />
            </>
          )}
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  )
}
