import type { ReactNode } from 'react'
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View, type TextInputProps, type ViewStyle } from 'react-native'

export const C = {
  brand: '#0F7B5F', brandDark: '#0A5C47', brandSoft: '#E7F5F0', accent: '#1D4ED8', bg: '#F9FAFB',
  text: '#111827', muted: '#6B7280', border: '#E5E7EB', red: '#B91C1C', redSoft: '#FEF2F2', amber: '#92400E', amberSoft: '#FFFBEB',
}

export function Btn({ title, onPress, variant = 'primary', disabled, loading, style, icon }: {
  title: string; onPress: () => void; variant?: 'primary' | 'secondary' | 'danger'; disabled?: boolean; loading?: boolean; style?: ViewStyle; icon?: ReactNode
}) {
  const bg = { primary: C.brand, secondary: '#fff', danger: C.red }[variant]
  const fg = variant === 'secondary' ? C.text : '#fff'
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={title} onPress={onPress} disabled={disabled || loading}
      style={({ pressed }) => [s.btn, { backgroundColor: bg, opacity: disabled ? 0.5 : pressed ? 0.85 : 1, borderWidth: variant === 'secondary' ? 1 : 0 }, style]}>
      {loading ? <ActivityIndicator color={fg} /> : <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>{icon}<Text style={[s.btnText, { color: fg }]}>{title}</Text></View>}
    </Pressable>
  )
}

export function Input({ label, error, ...p }: TextInputProps & { label: string; error?: string }) {
  return (
    <View style={{ marginBottom: 12 }}>
      <Text style={s.label}>{label}</Text>
      <TextInput {...p} accessibilityLabel={label} placeholderTextColor="#9CA3AF" style={[s.input, error ? { borderColor: C.red } : null]} />
      {error ? <Text style={{ color: C.red, fontSize: 12, marginTop: 4 }}>{error}</Text> : null}
    </View>
  )
}

export function Card({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  return <View style={[s.card, style]}>{children}</View>
}

export function H({ children }: { children: ReactNode }) {
  return <Text style={{ fontSize: 20, fontWeight: '700', color: C.text, marginBottom: 12 }}>{children}</Text>
}

export function Pill({ text, tone = 'gray' }: { text: string; tone?: 'gray' | 'green' | 'red' | 'amber' }) {
  const m = { gray: ['#F3F4F6', '#374151'], green: ['#D1FAE5', '#065F46'], red: ['#FEE2E2', '#991B1B'], amber: ['#FEF3C7', '#92400E'] }[tone]
  return <Text style={{ backgroundColor: m[0], color: m[1], paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999, fontSize: 12, fontWeight: '600', overflow: 'hidden', alignSelf: 'flex-start' }}>{text}</Text>
}

export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null
  const e = error as any
  return (
    <View style={{ backgroundColor: C.redSoft, padding: 10, borderRadius: 8, marginVertical: 8 }}>
      <Text style={{ color: C.red }}>{e.message}</Text>
      {e.body?.issues?.map((i: any) => <Text key={i.code} style={{ color: C.red }}>• {i.message}</Text>)}
    </View>
  )
}

export const stockTone = (st: string) => (st === 'available' ? 'green' : st === 'low_stock' ? 'amber' : 'gray') as 'green'

export const s = StyleSheet.create({
  btn: { minHeight: 52, borderRadius: 12, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16, borderColor: C.border },
  btnText: { fontSize: 16, fontWeight: '700' },
  label: { fontSize: 14, fontWeight: '600', color: '#374151', marginBottom: 6 },
  input: { minHeight: 52, borderWidth: 1, borderColor: '#D1D5DB', borderRadius: 12, paddingHorizontal: 14, fontSize: 16, backgroundColor: '#fff', color: C.text },
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: C.border, padding: 16, marginBottom: 12 },
  screen: { flex: 1, backgroundColor: C.bg },
  pad: { padding: 16, paddingBottom: 40 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  muted: { color: C.muted, fontSize: 13 },
})
