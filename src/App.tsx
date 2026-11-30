import { AuthProvider } from './app/AuthContext.tsx'
import { SettingsProvider } from './app/SettingsContext.tsx'
import { StatusProvider } from './app/StatusContext.tsx'
import { DataProvider } from './data/DataContext.tsx'
import { AppRoutes } from './routes.tsx'

export default function App() {
  return (
    <DataProvider>
      <AuthProvider>
        <SettingsProvider>
          <StatusProvider>
            <AppRoutes />
          </StatusProvider>
        </SettingsProvider>
      </AuthProvider>
    </DataProvider>
  )
}
