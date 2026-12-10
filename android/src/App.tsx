import { useEffect, useState, useSyncExternalStore } from 'react'
import { ActivityIndicator, Platform, View } from 'react-native'
import { NavigationContainer } from '@react-navigation/native'
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs'
import { createNativeStackNavigator } from '@react-navigation/native-stack'
import { QueryClient, QueryClientProvider, focusManager } from '@tanstack/react-query'
import { AppState } from 'react-native'
import { StatusBar } from 'expo-status-bar'
import * as Notifications from 'expo-notifications'
import * as Device from 'expo-device'
import Constants from 'expo-constants'
import { House, Package, Upload, UserRound } from 'lucide-react-native'
import { api, session } from './api'
import { C } from './ui'
import Login from './screens/Login'
import Dashboard from './screens/Dashboard'
import { InventoryList, MedicineEdit, Scanner, ImportScreen } from './screens/Inventory'
import { PublishScreen, HistoryScreen } from './screens/Publish'
import { ProfileScreen, QrScreen, SettingsScreen, NotificationsScreen } from './screens/Profile'

// Refetch when the app comes to the foreground so web-dashboard edits appear immediately.
AppState.addEventListener('change', (st) => focusManager.setFocused(st === 'active'))
const qc = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 5_000 } } })

Notifications.setNotificationHandler({
  handleNotification: async () => ({ shouldShowAlert: true, shouldPlaySound: true, shouldSetBadge: false }),
})

async function registerPush() {
  if (!Device.isDevice) return
  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('stock', { name: 'Stock reminders', importance: Notifications.AndroidImportance.HIGH })
  }
  const { status } = await Notifications.requestPermissionsAsync()
  if (status !== 'granted') return
  const projectId = (Constants.expoConfig?.extra as any)?.eas?.projectId
  try {
    const token = (await Notifications.getExpoPushTokenAsync({ projectId })).data
    await api.post('/api/v1/auth/push-token', { push_token: token })
  } catch { /* push is best-effort */ }
}

const Tab = createBottomTabNavigator()
const Stack = createNativeStackNavigator()

function Tabs() {
  return (
    <Tab.Navigator screenOptions={{ tabBarActiveTintColor: C.brand, tabBarLabelStyle: { fontSize: 12 }, tabBarStyle: { height: 64, paddingBottom: 8 }, headerTintColor: C.text }}>
      <Tab.Screen name="Home" component={Dashboard} options={{ title: 'Dashboard', tabBarIcon: ({ color }) => <House color={color} /> }} />
      <Tab.Screen name="Medicines" component={InventoryList} options={{ tabBarIcon: ({ color }) => <Package color={color} /> }} />
      <Tab.Screen name="Publish" component={PublishScreen} options={{ title: 'Weekly update', tabBarIcon: ({ color }) => <Upload color={color} /> }} />
      <Tab.Screen name="Profile" component={ProfileScreen} options={{ title: 'Pharmacy', tabBarIcon: ({ color }) => <UserRound color={color} /> }} />
    </Tab.Navigator>
  )
}

export default function App() {
  const [ready, setReady] = useState(false)
  const snap = useSyncExternalStore(session.subscribe, session.snapshot)
  useEffect(() => { session.load().finally(() => setReady(true)) }, [])
  useEffect(() => {
    if (!session.user) return
    api.get('/api/v1/pharmacies/mine').then((m) => { if (m[0] && !session.tenantId) session.setTenant(m[0].tenant_id) }).catch(() => {})
    registerPush()
  }, [snap])
  if (!ready) return <View style={{ flex: 1, justifyContent: 'center' }}><ActivityIndicator color={C.brand} size="large" /></View>
  return (
    <QueryClientProvider client={qc}>
      <StatusBar style="dark" />
      <NavigationContainer>
        <Stack.Navigator screenOptions={{ headerTintColor: C.text }}>
          {!session.user ? (
            <Stack.Screen name="Login" component={Login} options={{ headerShown: false }} />
          ) : (
            <>
              <Stack.Screen name="Tabs" component={Tabs} options={{ headerShown: false }} />
              <Stack.Screen name="MedicineEdit" component={MedicineEdit} options={{ title: 'Medicine' }} />
              <Stack.Screen name="Scanner" component={Scanner} options={{ title: 'Scan barcode' }} />
              <Stack.Screen name="Import" component={ImportScreen} options={{ title: 'Upload stock file' }} />
              <Stack.Screen name="History" component={HistoryScreen} options={{ title: 'Publication history' }} />
              <Stack.Screen name="Qr" component={QrScreen} options={{ title: 'QR code' }} />
              <Stack.Screen name="Settings" component={SettingsScreen} options={{ title: 'Account & devices' }} />
              <Stack.Screen name="Notifications" component={NotificationsScreen} />
            </>
          )}
        </Stack.Navigator>
      </NavigationContainer>
    </QueryClientProvider>
  )
}
