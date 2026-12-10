import { useState } from 'react'
import { KeyboardAvoidingView, ScrollView, Text, View } from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import { api, session } from '../api'
import { Btn, C, ErrorText, Input, s } from '../ui'

export default function Login() {
  const [mode, setMode] = useState<'otp' | 'pin'>('otp')
  const [step, setStep] = useState<'mobile' | 'code'>('mobile')
  const [mobile, setMobile] = useState('')
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [devOtp, setDevOtp] = useState<string | null>(null)
  const [err, setErr] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const run = async (fn: () => Promise<void>) => { setBusy(true); setErr(null); try { await fn() } catch (e) { setErr(e) } finally { setBusy(false) } }

  return (
    <SafeAreaView style={s.screen}>
      <KeyboardAvoidingView behavior="height" style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={{ padding: 24, paddingTop: 48 }} keyboardShouldPersistTaps="handled">
          <View style={{ width: 64, height: 64, borderRadius: 18, backgroundColor: C.brand, marginBottom: 16 }} />
          <Text style={{ fontSize: 28, fontWeight: '800', color: C.text }}>Dawayein</Text>
          <Text style={[s.muted, { fontSize: 15, marginBottom: 28 }]}>Manage your medical store's website and weekly stock from your phone.</Text>
          {mode === 'pin' ? (
            <>
              <Input label="Mobile number" keyboardType="phone-pad" value={mobile} onChangeText={setMobile} maxLength={13} />
              <Input label="PIN" keyboardType="number-pad" secureTextEntry value={code} onChangeText={setCode} maxLength={6} />
              <ErrorText error={err} />
              <Btn title="Log in" loading={busy} onPress={() => run(async () => {
                await session.set(await api.post('/api/v1/auth/login-pin', { mobile, pin: code, platform: 'android', device_name: 'Android' }))
              })} />
              <Btn title="Use OTP instead" variant="secondary" style={{ marginTop: 10 }} onPress={() => { setMode('otp'); setCode('') }} />
            </>
          ) : step === 'mobile' ? (
            <>
              <Input label="Mobile number" keyboardType="phone-pad" value={mobile} onChangeText={setMobile} placeholder="10-digit mobile" maxLength={13} />
              <Input label="Your name (first time only)" value={name} onChangeText={setName} />
              <ErrorText error={err} />
              <Btn title="Send OTP" loading={busy} onPress={() => run(async () => {
                const r = await api.post('/api/v1/auth/register', { mobile, full_name: name || undefined })
                setDevOtp(r.dev_otp ?? null); setStep('code')
              })} />
              <Btn title="Log in with PIN" variant="secondary" style={{ marginTop: 10 }} onPress={() => setMode('pin')} />
            </>
          ) : (
            <>
              <Text style={{ marginBottom: 12, color: C.text }}>Enter the 6-digit code sent to {mobile}</Text>
              <Input label="OTP" keyboardType="number-pad" textContentType="oneTimeCode" autoComplete="sms-otp" value={code} onChangeText={setCode} maxLength={6} autoFocus />
              {devOtp ? <Text style={{ backgroundColor: C.amberSoft, color: C.amber, padding: 8, borderRadius: 8, marginBottom: 8 }}>Development OTP: {devOtp}</Text> : null}
              <ErrorText error={err} />
              <Btn title="Verify" loading={busy} onPress={() => run(async () => {
                await session.set(await api.post('/api/v1/auth/verify-otp', { mobile, code, platform: 'android', device_name: 'Android' }))
              })} />
              <Btn title="Change number" variant="secondary" style={{ marginTop: 10 }} onPress={() => setStep('mobile')} />
            </>
          )}
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  )
}
