// React-Kontext für die Datenquelle. Bildschirme nutzen `useData()` und kennen nur das Interface `DataSource`.
import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import { DataError, type DataSource } from './DataSource.ts'
import { DemoSource } from './DemoSource.ts'
import { SupabaseSource, getSupabaseConfig } from './SupabaseSource.ts'
import { isDemoRequested, rememberDemo } from './mode.ts'

interface DataContextValue {
  source: DataSource
  /** true, wenn weder Demo noch Supabase-Konfiguration vorliegt (Login zeigt "Konfiguration fehlt"). */
  configMissing: boolean
  /** Demo-Modus starten (Login-Schalter "Demo ansehen"). */
  enterDemo: () => void
}

const Ctx = createContext<DataContextValue | null>(null)

let demoSingleton: DemoSource | null = null
let liveSingleton: SupabaseSource | null = null

function missingConfigSource(): DataSource {
  const fail = <T,>(): Promise<T> => Promise.reject(new DataError('Konfiguration fehlt.', 'unknown'))
  return {
    isDemo: false,
    getSession: () => Promise.resolve(null),
    signIn: fail,
    signOut: () => Promise.resolve(),
    getDailyRange: fail,
    getIntraday: fail,
    getActivities: fail,
    getActivity: fail,
    getSettings: fail,
    saveSettings: fail,
    getJournalQuestions: fail,
    upsertJournalQuestion: fail,
    getJournalEntries: fail,
    setJournalAnswer: fail,
    getJournalImpacts: fail,
    getEvents: fail,
    saveEvent: fail,
    deleteEvent: fail,
    getLatestSyncRuns: fail,
    getSyncState: fail,
    getLatestProbe: fail,
  }
}
const unconfigured = missingConfigSource()

export function DataProvider({ children }: { children: ReactNode }) {
  const [demo, setDemo] = useState<boolean>(() => {
    const d = isDemoRequested()
    if (d) rememberDemo()
    return d
  })
  const value = useMemo<DataContextValue>(() => {
    const cfg = getSupabaseConfig()
    let source: DataSource
    if (demo) {
      demoSingleton ??= new DemoSource()
      source = demoSingleton
    } else if (cfg) {
      liveSingleton ??= new SupabaseSource(cfg)
      source = liveSingleton
    } else {
      source = unconfigured
    }
    return {
      source,
      configMissing: !demo && !cfg,
      enterDemo: () => {
        rememberDemo()
        setDemo(true)
      },
    }
  }, [demo])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

/** Aktive Datenquelle (Demo oder Supabase). */
export function useData(): DataSource {
  const v = useContext(Ctx)
  if (!v) throw new Error('useData() außerhalb von <DataProvider>')
  return v.source
}
/** Erweiterter Zugriff: configMissing, enterDemo. */
export function useDataContext(): DataContextValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useDataContext() außerhalb von <DataProvider>')
  return v
}
