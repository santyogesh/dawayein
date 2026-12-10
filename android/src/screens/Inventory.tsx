import { useState } from 'react'
import { Alert, FlatList, Pressable, ScrollView, Text, TextInput, View } from 'react-native'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigation, useRoute } from '@react-navigation/native'
import { CameraView, useCameraPermissions } from 'expo-camera'
import * as DocumentPicker from 'expo-document-picker'
import { Plus, ScanBarcode, Search, FileUp } from 'lucide-react-native'
import { api, fmt } from '../api'
import { Btn, C, Card, ErrorText, Input, Pill, s, stockTone } from '../ui'

export function InventoryList() {
  const nav = useNavigation<any>()
  const [q, setQ] = useState('')
  const list = useQuery({ queryKey: ['inventory', q], queryFn: () => api.get(`/api/v1/inventory?page_size=200&q=${encodeURIComponent(q)}`) })
  return (
    <View style={s.screen}>
      <View style={{ padding: 12, gap: 8 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#D1D5DB', paddingHorizontal: 12 }}>
          <Search color={C.muted} size={18} />
          <TextInput value={q} onChangeText={setQ} placeholder="Search medicine or salt" accessibilityLabel="Search medicines" style={{ flex: 1, minHeight: 48, fontSize: 16, marginLeft: 8 }} />
          <Pressable accessibilityLabel="Scan barcode" onPress={() => nav.navigate('Scanner', { mode: 'search' })} style={{ padding: 8 }}><ScanBarcode color={C.brand} /></Pressable>
        </View>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Btn title="Add" icon={<Plus color="#fff" size={18} />} style={{ flex: 1 }} onPress={() => nav.navigate('MedicineEdit', {})} />
          <Btn title="Upload file" variant="secondary" icon={<FileUp color={C.text} size={18} />} style={{ flex: 1 }} onPress={() => nav.navigate('Import')} />
        </View>
      </View>
      <ErrorText error={list.error} />
      <FlatList
        data={list.data?.items ?? []}
        keyExtractor={(i: any) => i.id}
        refreshing={list.isFetching}
        onRefresh={list.refetch}
        contentContainerStyle={{ paddingHorizontal: 12, paddingBottom: 24 }}
        ListEmptyComponent={!list.isLoading ? <Text style={[s.muted, { textAlign: 'center', padding: 24 }]}>No medicines found.</Text> : null}
        renderItem={({ item }: any) => (
          <Pressable onPress={() => nav.navigate('MedicineEdit', { item })} style={[s.card, { marginBottom: 8 }]} accessibilityRole="button">
            <View style={s.row}>
              <View style={{ flex: 1, paddingRight: 8 }}>
                <Text style={{ fontSize: 16, fontWeight: '700', color: C.text }}>{item.name}</Text>
                <Text style={s.muted} numberOfLines={1}>{item.composition ?? item.generic_name} · {item.manufacturer}</Text>
              </View>
              <View style={{ alignItems: 'flex-end', gap: 4 }}>
                <Pill text={item.status.replace(/_/g, ' ')} tone={stockTone(item.status)} />
                <Text style={{ fontWeight: '700' }}>Qty {item.quantity}</Text>
              </View>
            </View>
          </Pressable>
        )}
      />
    </View>
  )
}

const FIELDS: [string, string][] = [['name', 'Medicine name *'], ['brand_name', 'Brand'], ['generic_name', 'Generic name'], ['composition', 'Composition'], ['strength', 'Strength'], ['dosage_form', 'Dosage form'], ['pack_size', 'Pack size'], ['manufacturer', 'Manufacturer'], ['mrp', 'MRP (₹)'], ['barcode', 'Barcode']]

export function MedicineEdit() {
  const nav = useNavigation<any>()
  const route = useRoute<any>()
  const qc = useQueryClient()
  const item = route.params?.item
  const [f, setF] = useState<Record<string, string>>(() => Object.fromEntries(FIELDS.map(([k]) => [k, item?.[k] ?? route.params?.[k] ?? ''])))
  const [qty, setQty] = useState(String(item?.quantity ?? 0))
  const [status, setStatus] = useState<string | null>(item?.status_override ?? null)
  const save = useMutation({
    mutationFn: () => {
      const body: any = Object.fromEntries(FIELDS.map(([k]) => [k, f[k] === '' ? null : f[k]]))
      body.quantity = Number(qty) || 0
      if (status) body.status_override = status
      else if (item) body.clear_status_override = true
      return item ? api.patch(`/api/v1/inventory/${item.id}`, { ...body, expected_version: item.version }) : api.post('/api/v1/inventory', body)
    },
    onSuccess: () => { qc.invalidateQueries(); nav.goBack() },
  })
  const del = useMutation({ mutationFn: () => api.del(`/api/v1/inventory/${item.id}`), onSuccess: () => { qc.invalidateQueries(); nav.goBack() } })
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      <Card>
        <Text style={s.label}>Quantity in stock</Text>
        <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
          <Btn title="−" variant="secondary" style={{ width: 56 }} onPress={() => setQty(String(Math.max(0, (Number(qty) || 0) - 1)))} />
          <TextInput value={qty} onChangeText={setQty} keyboardType="number-pad" accessibilityLabel="Quantity" style={[s.input, { flex: 1, textAlign: 'center', fontSize: 22, fontWeight: '700' }]} />
          <Btn title="+" variant="secondary" style={{ width: 56 }} onPress={() => setQty(String((Number(qty) || 0) + 1))} />
        </View>
        <Text style={[s.label, { marginTop: 12 }]}>Availability shown to customers</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          {[[null, 'Auto'], ['available', 'Available'], ['low_stock', 'Low'], ['out_of_stock', 'Out of stock']].map(([v, l]) => (
            <Pressable key={l} onPress={() => setStatus(v)} accessibilityRole="radio" accessibilityState={{ selected: status === v }}
              style={{ paddingHorizontal: 14, minHeight: 44, justifyContent: 'center', borderRadius: 999, borderWidth: 1, borderColor: status === v ? C.brand : C.border, backgroundColor: status === v ? C.brandSoft : '#fff' }}>
              <Text style={{ fontWeight: '600', color: status === v ? C.brandDark : C.text }}>{l}</Text>
            </Pressable>
          ))}
        </View>
      </Card>
      {FIELDS.map(([k, l]) => (
        <Input key={k} label={l} value={f[k]} onChangeText={(v) => setF({ ...f, [k]: v })} keyboardType={k === 'mrp' ? 'decimal-pad' : 'default'} />
      ))}
      <Btn title="Scan barcode into this medicine" variant="secondary" onPress={() => nav.navigate('Scanner', { mode: 'fill', onScan: undefined, ...f })} style={{ marginBottom: 12 }} />
      <ErrorText error={save.error ?? del.error} />
      <Btn title="Save" loading={save.isPending} onPress={() => save.mutate()} />
      {item && <Btn title="Remove medicine" variant="danger" style={{ marginTop: 12 }} onPress={() => Alert.alert('Remove?', `${item.name} will be removed from the next public stock list.`, [{ text: 'Cancel' }, { text: 'Remove', style: 'destructive', onPress: () => del.mutate() }])} />}
      <Text style={[s.muted, { marginTop: 12 }]}>Changes are saved to your private inventory. Customers see them after your next weekly publication.</Text>
    </ScrollView>
  )
}

export function Scanner() {
  const nav = useNavigation<any>()
  const route = useRoute<any>()
  const [perm, request] = useCameraPermissions()
  const [done, setDone] = useState(false)
  if (!perm) return null
  if (!perm.granted) return (
    <View style={[s.screen, s.pad]}><Text style={{ marginBottom: 12 }}>Camera access is needed to scan barcodes.</Text><Btn title="Allow camera" onPress={request} /></View>
  )
  return (
    <CameraView style={{ flex: 1 }} barcodeScannerSettings={{ barcodeTypes: ['ean13', 'ean8', 'upc_a', 'code128', 'qr', 'datamatrix'] }}
      onBarcodeScanned={async ({ data }) => {
        if (done) return
        setDone(true)
        const res = await api.get(`/api/v1/inventory?q=${encodeURIComponent(data)}`).catch(() => null)
        const hit = res?.items?.find((i: any) => i.barcode === data)
        if (hit) nav.replace('MedicineEdit', { item: hit })
        else nav.replace('MedicineEdit', { ...route.params, barcode: data })
      }} />
  )
}

export function ImportScreen() {
  const qc = useQueryClient()
  const [res, setRes] = useState<any>(null)
  const upload = useMutation({
    mutationFn: async () => {
      const pick = await DocumentPicker.getDocumentAsync({ type: ['text/csv', 'text/comma-separated-values', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'], copyToCacheDirectory: true })
      if (pick.canceled) return null
      const a = pick.assets[0]
      const fd = new FormData()
      fd.append('file', { uri: a.uri, name: a.name, type: a.mimeType ?? 'text/csv' } as any)
      return api.post('/api/v1/inventory/import', fd)
    },
    onSuccess: (r) => r && setRes(r),
  })
  const confirm = useMutation({ mutationFn: () => api.post(`/api/v1/inventory/imports/${res.id}/confirm`), onSuccess: (r) => { setRes({ ...res, status: 'applied', applied: r }); qc.invalidateQueries() } })
  const hist = useQuery({ queryKey: ['imports'], queryFn: () => api.get('/api/v1/inventory/imports') })
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad}>
      <Card>
        <Text style={{ marginBottom: 10 }}>Upload a CSV or Excel stock file from your billing software. We check every row first. Nothing changes until you confirm.</Text>
        <Btn title="Choose file" onPress={() => upload.mutate()} loading={upload.isPending} />
        <Text style={[s.muted, { marginTop: 8 }]}>Get the template from the web dashboard (Bulk upload → CSV template).</Text>
      </Card>
      <ErrorText error={upload.error ?? confirm.error} />
      {res && (
        <Card>
          <Text style={{ fontWeight: '700', fontSize: 16 }}>{res.filename}</Text>
          <Text>{res.valid_rows} of {res.total_rows} rows OK · {res.to_create} new · {res.to_update} updated</Text>
          {res.error_rows > 0 && <Text style={{ color: C.red }}>{res.error_rows} rows have problems and will be skipped:</Text>}
          {res.errors.slice(0, 20).map((e: any, i: number) => <Text key={i} style={s.muted}>Row {e.row_number}: {e.message}</Text>)}
          {res.status === 'validated' && <Btn title={`Save ${res.valid_rows} rows`} style={{ marginTop: 12 }} loading={confirm.isPending} onPress={() => confirm.mutate()} />}
          {res.status === 'applied' && <Text style={{ color: C.brand, marginTop: 8, fontWeight: '700' }}>Saved. Now publish your weekly stock.</Text>}
        </Card>
      )}
      <Text style={[s.label, { marginTop: 8 }]}>Previous uploads</Text>
      {hist.data?.map((h: any) => <Text key={h.id} style={s.muted}>{fmt(h.created_at)} · {h.filename} · {h.status}</Text>)}
    </ScrollView>
  )
}
