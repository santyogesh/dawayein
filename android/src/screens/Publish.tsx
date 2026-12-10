import { useMemo, useState } from 'react'
import { Pressable, RefreshControl, ScrollView, Text, View } from 'react-native'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigation } from '@react-navigation/native'
import * as Crypto from 'expo-crypto'
import { CheckCircle2, Square, SquareCheck } from 'lucide-react-native'
import { api, fmt } from '../api'
import { Btn, C, Card, ErrorText, Pill, s, stockTone } from '../ui'

/** Weekly publication: review -> explicit confirmation -> immutable snapshot. */
export function PublishScreen() {
  const nav = useNavigation<any>()
  const qc = useQueryClient()
  const [ack, setAck] = useState(false)
  const idem = useMemo(() => Crypto.randomUUID(), [])
  const pv = useQuery({ queryKey: ['preview'], queryFn: () => api.post('/api/v1/stock-publications/preview') })
  const pub = useMutation({
    mutationFn: () => api.post('/api/v1/stock-publications', {
      idempotency_key: idem, confirm: true, confirmation_text: pv.data.confirmation_text,
      expected_content_hash: pv.data.content_hash, client_platform: 'android',
    }),
    onSuccess: () => qc.invalidateQueries(),
  })
  if (pub.data) return (
    <View style={[s.screen, s.pad, { alignItems: 'center', justifyContent: 'center' }]}>
      <CheckCircle2 color={C.brand} size={64} />
      <Text style={{ fontSize: 22, fontWeight: '800', marginTop: 12 }}>Published</Text>
      <Text style={[s.muted, { textAlign: 'center', marginVertical: 8 }]}>Version {pub.data.publication.version} with {pub.data.publication.item_count} medicines is now on your website.</Text>
      <Btn title="Done" onPress={() => { pub.reset(); setAck(false); nav.navigate('Home') }} style={{ alignSelf: 'stretch' }} />
    </View>
  )
  const d = pv.data
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad} refreshControl={<RefreshControl refreshing={pv.isFetching} onRefresh={pv.refetch} />}>
      <ErrorText error={pv.error} />
      {d && (
        <>
          <Card>
            <Text style={{ fontSize: 17, fontWeight: '700' }}>Step 1: Check your stock</Text>
            <Text style={s.muted}>{d.item_count} medicines · {d.available_count} available · {d.out_of_stock_count} out of stock</Text>
            <Text style={s.muted}>Since last update: {d.changes_since_last.added} added, {d.changes_since_last.availability_changed} changed, {d.changes_since_last.removed} removed</Text>
            <Btn title="Edit medicines" variant="secondary" style={{ marginTop: 10 }} onPress={() => nav.navigate('Medicines')} />
          </Card>
          {d.issues.length > 0 && (
            <Card style={{ backgroundColor: C.amberSoft }}>
              {d.issues.map((i: any) => <Text key={i.code} style={{ color: C.amber }}>• {i.message}{i.blocking ? '' : ' (recommended)'}</Text>)}
            </Card>
          )}
          <Card>
            <Text style={{ fontSize: 17, fontWeight: '700', marginBottom: 8 }}>Step 2: What customers will see</Text>
            {d.items.slice(0, 100).map((i: any) => (
              <View key={i.medicine_id} style={[s.row, { paddingVertical: 6, borderBottomWidth: 1, borderColor: C.border }]}>
                <Text style={{ flex: 1 }} numberOfLines={1}>{i.name}</Text>
                <Pill text={i.availability.replace(/_/g, ' ')} tone={stockTone(i.availability)} />
              </View>
            ))}
            {d.items.length > 100 && <Text style={s.muted}>…and {d.items.length - 100} more</Text>}
          </Card>
          <Card>
            <Text style={{ fontSize: 17, fontWeight: '700', marginBottom: 8 }}>Step 3: Confirm</Text>
            <Pressable onPress={() => setAck(!ack)} accessibilityRole="checkbox" accessibilityState={{ checked: ack }} style={{ flexDirection: 'row', gap: 10, minHeight: 48 }}>
              {ack ? <SquareCheck color={C.brand} size={28} /> : <Square color={C.muted} size={28} />}
              <Text style={{ flex: 1 }}>{d.confirmation_text}</Text>
            </Pressable>
            <ErrorText error={pub.error} />
            <Btn title="Confirm and publish" disabled={!ack || !d.can_publish} loading={pub.isPending} onPress={() => pub.mutate()} style={{ marginTop: 8 }} />
          </Card>
          <Btn title="Publication history" variant="secondary" onPress={() => nav.navigate('History')} />
        </>
      )}
    </ScrollView>
  )
}

export function HistoryScreen() {
  const h = useQuery({ queryKey: ['history'], queryFn: () => api.get('/api/v1/stock-publications/history?page_size=100') })
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad}>
      {h.data?.items.map((p: any) => (
        <Card key={p.id}>
          <Text style={{ fontWeight: '700' }}>Version {p.version} · {fmt(p.published_at)}</Text>
          <Text style={s.muted}>{p.item_count} medicines, {p.available_count} available · by {p.published_by_name} from {p.client_platform}</Text>
        </Card>
      ))}
    </ScrollView>
  )
}
