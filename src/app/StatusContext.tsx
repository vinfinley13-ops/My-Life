// Sync-Status (sync_state, letzte Läufe) für Banner und Einstellungen. Lädt bei Anmeldung, alle 5 Minuten und beim Zurückkehren in die App.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useData } from '../data/DataContext.tsx'
import { DataError, toDataError } from '../data/DataSource.ts'
import { diffDays, todayISO } from '../lib/dates.ts'
import { hoursSince } from '../lib/format.ts'
import { useNow } from '../lib/hooks.ts'
import type { SyncRunRow, SyncStateRow } from '../types/db.ts'
import { useAuth } from './AuthContext.tsx'
import { useSettings } from './SettingsContext.tsx'

interface StatusValue {
  syncState: SyncStateRow | null
  /** Letzte Läufe, neueste zuerst (bis zu 10). */
  runs: SyncRunRow[]
  loaded: boolean
  error: DataError | null
  reload: () => Promise<void>
}
const Ctx = createContext<StatusValue | null>(null)

export function StatusProvider({ children }: { children: ReactNode }) {
  const source = useData()
  const { session } = useAuth()
  const authed = !!session
  const [syncState, setSyncState] = useState<SyncStateRow | null>(null)
  const [runs, setRuns] = useState<SyncRunRow[]>([])
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState<DataError | null>(null)

  const reload = useCallback(async () => {
    if (!authed) return
    try {
      const [st, rs] = await Promise.all([source.getSyncState(), source.getLatestSyncRuns(10)])
      setSyncState(st)
      setRuns(rs)
      setError(null)
    } catch (e) {
      setError(toDataError(e))
    } finally {
      setLoaded(true)
    }
  }, [source, authed])

  useEffect(() => {
    if (!authed) {
      setLoaded(false)
      return
    }
    void reload()
    const id = window.setInterval(() => void reload(), 5 * 60000)
    const onVis = () => { if (document.visibilityState === 'visible') void reload() }
    document.addEventListener('visibilitychange', onVis)
    return () => {
      window.clearInterval(id)
      document.removeEventListener('visibilitychange', onVis)
    }
  }, [authed, reload])

  const value = useMemo(() => ({ syncState, runs, loaded, error, reload }), [syncState, runs, loaded, error, reload])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useSyncStatus(): StatusValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useSyncStatus() außerhalb von <StatusProvider>')
  return v
}

export interface BannerItem {
  id: string
  tone: 'warn' | 'alert'
  title: string
  text?: string
  action?: { label: string; to: string }
}

/**
 * Status-Banner nach SPEC 6.5 (rote zuerst):
 *  - letzter Lauf `auth_error` → rot "Garmin-Key ungültig oder abgelaufen …"
 *  - Key-Ablaufdatum ≤ 14 Tage → gelb "Garmin-Key läuft in x Tagen ab"; abgelaufen → rot
 *  - letzter erfolgreicher Sync > 24 h → gelb "Letzter Sync vor x Std. …"
 * `rate_limited`/`partial` erzeugen bewusst kein Banner (nur graue Zeile in den Einstellungen).
 * Der Shell zeigt diese Liste automatisch oben auf jedem Bildschirm (<BannerStack />).
 */
export function useBanners(): BannerItem[] {
  const { settings } = useSettings()
  const { syncState, runs } = useSyncStatus()
  const now = useNow(60000)
  const items: BannerItem[] = []

  if (runs[0]?.status === 'auth_error') {
    items.push({
      id: 'auth_error',
      tone: 'alert',
      title: 'Garmin-Key ungültig oder abgelaufen',
      text: 'Neuen Key erzeugen.',
      action: { label: 'Anleitung', to: '/settings#garmin-key' },
    })
  }

  const exp = settings?.garmin_key_expires_on
  if (exp) {
    const days = diffDays(todayISO(now), exp)
    if (days < 0) {
      items.push({
        id: 'key_expired',
        tone: 'alert',
        title: 'Garmin-Key ist abgelaufen',
        text: days === -1 ? 'Seit gestern. Neuen Key erzeugen.' : `Seit ${-days} Tagen. Neuen Key erzeugen.`,
        action: { label: 'Anleitung', to: '/settings#garmin-key' },
      })
    } else if (days <= 14) {
      items.push({
        id: 'key_expiring',
        tone: 'warn',
        title: days === 0 ? 'Garmin-Key läuft heute ab' : days === 1 ? 'Garmin-Key läuft in 1 Tag ab' : `Garmin-Key läuft in ${days} Tagen ab`,
        text: 'Rechtzeitig einen neuen Key erzeugen.',
        action: { label: 'Anleitung', to: '/settings#garmin-key' },
      })
    }
  }

  if (syncState?.last_success_at) {
    const h = hoursSince(syncState.last_success_at, now)
    if (h > 24) {
      items.push({
        id: 'sync_stale',
        tone: 'warn',
        title: `Letzter Sync vor ${h} Std.`,
        text: 'Prüfe GitHub Actions (Workflow deaktiviert? Key abgelaufen?)',
        action: { label: 'Status', to: '/settings#sync' },
      })
    }
  }
  return items.sort((a, b) => (a.tone === b.tone ? 0 : a.tone === 'alert' ? -1 : 1))
}
