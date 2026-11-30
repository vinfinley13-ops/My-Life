// Einstellungen (Tabelle settings) einmal laden und überall bereitstellen.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useData } from '../data/DataContext.tsx'
import { DataError, toDataError } from '../data/DataSource.ts'
import { setAppTimeZone } from '../lib/dates.ts'
import type { SettingsRow } from '../types/db.ts'
import { useAuth } from './AuthContext.tsx'

interface SettingsValue {
  /** null, solange nicht geladen oder noch keine Zeile existiert (der Sync legt sie an). */
  settings: SettingsRow | null
  loading: boolean
  error: DataError | null
  reload: () => Promise<void>
  /** Teil-Update speichern (Upsert) und danach neu laden. */
  save: (patch: Partial<SettingsRow>) => Promise<void>
}
const Ctx = createContext<SettingsValue | null>(null)

export function SettingsProvider({ children }: { children: ReactNode }) {
  const source = useData()
  const { session } = useAuth()
  const [settings, setSettings] = useState<SettingsRow | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<DataError | null>(null)
  const authed = !!session

  const reload = useCallback(async () => {
    if (!authed) return
    setLoading(true)
    try {
      const s = await source.getSettings()
      setSettings(s)
      setError(null)
      if (s?.timezone) setAppTimeZone(s.timezone)
    } catch (e) {
      setError(toDataError(e))
    } finally {
      setLoading(false)
    }
  }, [source, authed])

  useEffect(() => {
    if (!authed) {
      setSettings(null)
      return
    }
    void reload()
  }, [authed, reload])

  const save = useCallback(
    async (patch: Partial<SettingsRow>) => {
      await source.saveSettings(patch)
      await reload()
    },
    [source, reload],
  )

  const value = useMemo(() => ({ settings, loading, error, reload, save }), [settings, loading, error, reload, save])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

/** Einstellungen: `const { settings, save } = useSettings()`. */
export function useSettings(): SettingsValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useSettings() außerhalb von <SettingsProvider>')
  return v
}
