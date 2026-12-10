import { Linking, RefreshControl, ScrollView, Text, View } from 'react-native'
import { useQuery } from '@tanstack/react-query'
import { useNavigation } from '@react-navigation/native'
import { AlertTriangle, CheckCircle2 } from 'lucide-react-native'
import { api, fmt } from '../api'
import { Btn, C, Card, ErrorText, s } from '../ui'

const LABEL: Record<string, string> = { current: 'Up to date', due: 'Due soon', overdue: 'Overdue', never: 'Not published yet' }

export default function Dashboard() {
  const nav = useNavigation<any>()
  const d = useQuery({ queryKey: ['dashboard'], queryFn: () => api.get('/api/v1/pharmacies/me/dashboard'), refetchInterval: 30_000 })
  const x = d.data
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad} refreshControl={<RefreshControl refreshing={d.isFetching} onRefresh={d.refetch} />}>
      <ErrorText error={d.error} />
      {x && (
        <>
          <Text style={{ fontSize: 24, fontWeight: '800', color: C.text }}>{x.pharmacy_name}</Text>
          <Text style={{ color: C.accent, marginBottom: 16 }} onPress={() => Linking.openURL(x.public_url)}>{x.public_url.replace('https://', '')}</Text>
          {x.tenant_status !== 'active' && (
            <Card style={{ backgroundColor: C.amberSoft }}><Text style={{ color: C.amber }}>Your pharmacy is {x.tenant_status.replace('_', ' ')}. The public page goes live after approval.</Text></Card>
          )}
          <Card style={{ backgroundColor: x.freshness.status === 'current' ? C.brandSoft : C.redSoft }}>
            <View style={{ flexDirection: 'row', gap: 10, alignItems: 'center' }}>
              {x.freshness.status === 'current' ? <CheckCircle2 color={C.brand} /> : <AlertTriangle color={C.red} />}
              <Text style={{ fontSize: 17, fontWeight: '700', color: C.text }}>Stock: {LABEL[x.freshness.status]}</Text>
            </View>
            <Text style={[s.muted, { marginTop: 6 }]}>Last published: {fmt(x.last_published_at)}</Text>
            {x.freshness.next_due_at && <Text style={s.muted}>Next update due: {fmt(x.freshness.next_due_at)}</Text>}
          </Card>
          <Btn title="Do weekly stock update" onPress={() => nav.navigate('Publish')} style={{ minHeight: 60, marginBottom: 16 }} />
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
            {[['Total medicines', x.total_medicines, C.text], ['Available', x.available_medicines, C.brand], ['Out of stock', x.out_of_stock_medicines, C.red], ['Awaiting publication', x.changes_awaiting_publication, C.amber]].map(([l, v, c]) => (
              <View key={l as string} style={[s.card, { width: '48%', marginBottom: 0 }]}>
                <Text style={s.muted}>{l}</Text><Text style={{ fontSize: 26, fontWeight: '800', color: c as string }}>{v}</Text>
              </View>
            ))}
          </View>
          <View style={{ flexDirection: 'row', gap: 10, marginTop: 16 }}>
            <Btn title={`Alerts${x.unread_notifications ? ` (${x.unread_notifications})` : ''}`} variant="secondary" style={{ flex: 1 }} onPress={() => nav.navigate('Notifications')} />
            <Btn title="QR code" variant="secondary" style={{ flex: 1 }} onPress={() => nav.navigate('Qr')} />
          </View>
        </>
      )}
    </ScrollView>
  )
}
