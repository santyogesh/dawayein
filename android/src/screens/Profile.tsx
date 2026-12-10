import { useState } from 'react'
import { Linking, ScrollView, Share, Switch, Text, View } from 'react-native'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigation } from '@react-navigation/native'
import * as ImagePicker from 'expo-image-picker'
import * as FileSystem from 'expo-file-system'
import * as Sharing from 'expo-sharing'
import { API_BASE, api, fmt, session } from '../api'
import { Btn, C, Card, ErrorText, Input, Pill, s } from '../ui'

const FIELDS: [string, string][] = [['name', 'Pharmacy name *'], ['licence_holder_name', 'Licence holder *'], ['address_line', 'Licensed premises address *'], ['locality', 'Town'], ['district', 'District'], ['pincode', 'PIN code'], ['phone', 'Phone'], ['whatsapp', 'WhatsApp']]

export function ProfileScreen() {
  const nav = useNavigation<any>()
  const qc = useQueryClient()
  const p = useQuery({ queryKey: ['pharmacy'], queryFn: () => api.get('/api/v1/pharmacies/me') })
  const [f, setF] = useState<Record<string, string> | null>(null)
  const save = useMutation({ mutationFn: (b: object) => api.patch('/api/v1/pharmacies/me', b), onSuccess: () => qc.invalidateQueries({ queryKey: ['pharmacy'] }) })
  const photo = useMutation({
    mutationFn: async ({ kind, pharmacist_id, camera }: { kind: string; pharmacist_id?: string; camera: boolean }) => {
      const opts: ImagePicker.ImagePickerOptions = { mediaTypes: ['images'], quality: 0.7, allowsEditing: true, aspect: kind === 'logo' ? [1, 1] : [4, 5] }
      if (camera) await ImagePicker.requestCameraPermissionsAsync()
      const r = camera ? await ImagePicker.launchCameraAsync(opts) : await ImagePicker.launchImageLibraryAsync(opts)
      if (r.canceled) return
      const a = r.assets[0]
      const fd = new FormData()
      fd.append('kind', kind)
      if (pharmacist_id) fd.append('pharmacist_id', pharmacist_id)
      fd.append('file', { uri: a.uri, name: 'photo.jpg', type: a.mimeType ?? 'image/jpeg' } as any)
      return api.post('/api/v1/pharmacies/me/documents', fd)
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['pharmacy'] }),
  })
  if (!p.data) return <ErrorText error={p.error} />
  const d = p.data
  const form = f ?? Object.fromEntries(FIELDS.map(([k]) => [k, d[k] ?? '']))
  const ph = d.pharmacists[0]
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      <View style={{ flexDirection: 'row', gap: 8, marginBottom: 12 }}>
        <Btn title="QR code" variant="secondary" style={{ flex: 1 }} onPress={() => nav.navigate('Qr')} />
        <Btn title="Account" variant="secondary" style={{ flex: 1 }} onPress={() => nav.navigate('Settings')} />
      </View>
      <Card>
        <View style={[s.row, { marginBottom: 8 }]}><Text style={{ fontWeight: '700', fontSize: 16 }}>Licence</Text><Pill text={d.licences[0]?.verification_status ?? 'missing'} /></View>
        <Text>No. {d.licences[0]?.licence_number ?? '—'}</Text>
        <Text style={s.muted}>To change the licence number, use the web dashboard. It needs re-verification.</Text>
      </Card>
      <Card>
        <View style={[s.row, { marginBottom: 8 }]}><Text style={{ fontWeight: '700', fontSize: 16 }}>Registered pharmacist</Text>{ph && <Pill text={ph.verification_status} tone={ph.verification_status === 'verified' ? 'green' : 'gray'} />}</View>
        {ph ? (
          <>
            <Text>{ph.full_name} · {ph.registration_number}</Text>
            <Text style={s.muted}>{ph.pharmacy_council}</Text>
            {!ph.photo_document_id && <Text style={{ color: C.amber, marginTop: 4 }}>Photo missing (reported as required)</Text>}
            <View style={{ flexDirection: 'row', gap: 8, marginTop: 10 }}>
              <Btn title="Take photo" style={{ flex: 1 }} onPress={() => photo.mutate({ kind: 'pharmacist_photo', pharmacist_id: ph.id, camera: true })} loading={photo.isPending} />
              <Btn title="From gallery" variant="secondary" style={{ flex: 1 }} onPress={() => photo.mutate({ kind: 'pharmacist_photo', pharmacist_id: ph.id, camera: false })} />
            </View>
          </>
        ) : <Text style={s.muted}>Add the pharmacist from the web dashboard.</Text>}
      </Card>
      <Card>
        <Text style={{ fontWeight: '700', fontSize: 16, marginBottom: 8 }}>Business details</Text>
        {FIELDS.map(([k, l]) => <Input key={k} label={l} value={form[k]} onChangeText={(v) => setF({ ...form, [k]: v })} keyboardType={['phone', 'whatsapp', 'pincode'].includes(k) ? 'phone-pad' : 'default'} />)}
        <Text style={[s.muted, { marginBottom: 8 }]}>Changing name or address sends your profile for re-verification.</Text>
        <ErrorText error={save.error ?? photo.error} />
        <Btn title="Save details" loading={save.isPending} onPress={() => save.mutate(Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v === '' ? null : v])))} />
        <Btn title="Upload logo" variant="secondary" style={{ marginTop: 8 }} onPress={() => photo.mutate({ kind: 'logo', camera: false })} />
      </Card>
    </ScrollView>
  )
}

export function QrScreen() {
  const p = useQuery({ queryKey: ['pharmacy'], queryFn: () => api.get('/api/v1/pharmacies/me') })
  const [err, setErr] = useState<unknown>(null)
  const download = async (path: string, name: string, mime: string) => {
    try {
      const dest = FileSystem.cacheDirectory + name
      const r = await FileSystem.downloadAsync(API_BASE + path, dest, { headers: api.authHeaders() })
      if (r.status !== 200) throw new Error('Download failed')
      await Sharing.shareAsync(r.uri, { mimeType: mime })
    } catch (e) { setErr(e) }
  }
  if (!p.data) return null
  const url = p.data.public_url
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad}>
      <Card>
        <Text style={{ fontSize: 16 }}>Your QR code always opens</Text>
        <Text style={{ color: C.accent, fontWeight: '700', marginVertical: 6 }} onPress={() => Linking.openURL(url)}>{url}</Text>
        <Text style={s.muted}>It never changes when you update stock. Print it once for the billing counter.</Text>
      </Card>
      <ErrorText error={err} />
      <Btn title="Printable poster (PDF)" onPress={() => download('/api/v1/pharmacies/me/qr-poster.pdf', 'dawayein-poster.pdf', 'application/pdf')} />
      <Btn title="QR image (PNG)" variant="secondary" style={{ marginTop: 10 }} onPress={() => download('/api/v1/pharmacies/me/qr.png', 'dawayein-qr.png', 'image/png')} />
      <Btn title="QR vector (SVG)" variant="secondary" style={{ marginTop: 10 }} onPress={() => download('/api/v1/pharmacies/me/qr.svg', 'dawayein-qr.svg', 'image/svg+xml')} />
      <Btn title="Share link on WhatsApp" variant="secondary" style={{ marginTop: 10 }}
        onPress={() => Linking.openURL(`whatsapp://send?text=${encodeURIComponent(`${p.data.name}: licence, pharmacist and medicine stock - ${url}`)}`).catch(() => Share.share({ message: url }))} />
    </ScrollView>
  )
}

const PREF_LABEL: Record<string, string> = { stock_due: 'Weekly update due', stock_overdue: 'Overdue updates', import_failed: 'Failed imports', verification: 'Verification updates', doc_expiry: 'Document expiry' }

export function SettingsScreen() {
  const qc = useQueryClient()
  const sessions = useQuery({ queryKey: ['sessions'], queryFn: () => api.get('/api/v1/auth/sessions') })
  const prefs = useQuery({ queryKey: ['prefs'], queryFn: () => api.get('/api/v1/pharmacies/me/notification-preferences') })
  const setPref = useMutation({ mutationFn: (b: object) => api.put('/api/v1/pharmacies/me/notification-preferences', b), onSuccess: () => qc.invalidateQueries({ queryKey: ['prefs'] }) })
  const [pin, setPin] = useState('')
  const pinM = useMutation({ mutationFn: () => api.post('/api/v1/auth/pin', { pin }) })
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad}>
      <Card>
        <Text style={{ fontWeight: '700', fontSize: 16, marginBottom: 8 }}>Notifications</Text>
        {prefs.data && Object.keys(PREF_LABEL).map((k) => (
          <View key={k} style={[s.row, { minHeight: 48 }]}>
            <Text>{PREF_LABEL[k]}</Text>
            <Switch value={!!prefs.data[k]} onValueChange={(v) => setPref.mutate({ [k]: v })} trackColor={{ true: C.brand }} accessibilityLabel={PREF_LABEL[k]} />
          </View>
        ))}
      </Card>
      <Card>
        <Text style={{ fontWeight: '700', fontSize: 16, marginBottom: 8 }}>Quick-login PIN</Text>
        <Input label="4–6 digit PIN" keyboardType="number-pad" secureTextEntry value={pin} onChangeText={setPin} maxLength={6} />
        <ErrorText error={pinM.error} />
        <Btn title={pinM.isSuccess ? 'PIN saved' : 'Set PIN'} onPress={() => pinM.mutate()} loading={pinM.isPending} />
      </Card>
      <Card>
        <Text style={{ fontWeight: '700', fontSize: 16, marginBottom: 8 }}>Logged-in devices</Text>
        {sessions.data?.map((x: any) => <Text key={x.id} style={s.muted}>{x.platform ?? 'device'} · last used {fmt(x.last_used_at)}{x.current ? ' (this phone)' : ''}</Text>)}
        <Btn title="Log out of all devices" variant="danger" style={{ marginTop: 10 }} onPress={async () => { await api.post('/api/v1/auth/logout-all').catch(() => {}); await session.set(null); qc.clear() }} />
        <Btn title="Log out" variant="secondary" style={{ marginTop: 10 }} onPress={async () => { await api.post('/api/v1/auth/logout').catch(() => {}); await session.set(null); qc.clear() }} />
      </Card>
    </ScrollView>
  )
}

export function NotificationsScreen() {
  const n = useQuery({ queryKey: ['notifications'], queryFn: () => api.get('/api/v1/pharmacies/me/notifications') })
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad}>
      {n.data?.length === 0 && <Text style={s.muted}>No notifications.</Text>}
      {n.data?.map((x: any) => (
        <Card key={x.id}><Text style={{ fontWeight: '700' }}>{x.title}</Text><Text>{x.body}</Text><Text style={s.muted}>{fmt(x.created_at)}</Text></Card>
      ))}
    </ScrollView>
  )
}
