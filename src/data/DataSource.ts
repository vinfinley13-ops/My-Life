// Datenzugriff der App (SPEC 6.2). Bildschirme kennen ausschließlich dieses Interface.
// Implementierungen: SupabaseSource (echt, RLS) und DemoSource (Beispieldaten, nur Speicher).
import type {
  ActivityRow,
  DailyMetricsRow,
  EventRow,
  ISODate,
  IntradaySeriesRow,
  JournalEntryRow,
  JournalImpactRow,
  JournalQuestionRow,
  ProbeDumpRow,
  SettingsRow,
  SyncRunRow,
  SyncStateRow,
} from '../types/db.ts'

export interface DataSource {
  isDemo: boolean
  getSession(): Promise<{ email: string } | null>
  signIn(email: string, password: string): Promise<void> // Fehlertext deutsch
  signOut(): Promise<void>
  getDailyRange(from: ISODate, to: ISODate): Promise<DailyMetricsRow[]> // order date asc
  getIntraday(date: ISODate): Promise<IntradaySeriesRow[]>
  getActivities(from: ISODate, to: ISODate): Promise<ActivityRow[]> // order start_at desc
  getActivity(id: number): Promise<ActivityRow | null>
  getSettings(): Promise<SettingsRow | null>
  saveSettings(patch: Partial<SettingsRow>): Promise<void> // upsert user_id
  getJournalQuestions(): Promise<JournalQuestionRow[]>
  upsertJournalQuestion(q: Partial<JournalQuestionRow>): Promise<void>
  getJournalEntries(from: ISODate, to: ISODate): Promise<JournalEntryRow[]>
  setJournalAnswer(date: ISODate, questionId: string, answer: boolean | null): Promise<void> // null = löschen
  getJournalImpacts(): Promise<JournalImpactRow[]>
  getEvents(from?: ISODate, to?: ISODate): Promise<EventRow[]> // überlappend
  saveEvent(e: Partial<EventRow>): Promise<void>
  deleteEvent(id: string): Promise<void>
  getLatestSyncRuns(limit: number): Promise<SyncRunRow[]>
  getSyncState(): Promise<SyncStateRow | null>
  getLatestProbe(): Promise<ProbeDumpRow | null>
}

export type DataErrorKind = 'network' | 'auth' | 'permission' | 'validation' | 'unknown'

/** Fehler der Datenschicht. `message` ist immer ein deutscher, anzeigbarer Text. */
export class DataError extends Error {
  kind: DataErrorKind
  /** true bei Verbindungs-/Serverfehlern: Das Supabase-Projekt könnte pausiert sein (Free-Plan). */
  maybePaused: boolean
  constructor(message: string, kind: DataErrorKind = 'unknown', maybePaused = false) {
    super(message)
    this.name = 'DataError'
    this.kind = kind
    this.maybePaused = maybePaused
  }
}

/** Beliebigen Fehler in einen DataError mit deutschem Text umwandeln. */
export function toDataError(e: unknown): DataError {
  if (e instanceof DataError) return e
  const msg = e instanceof Error ? e.message : String(e)
  if (/failed to fetch|networkerror|load failed|network request failed|fetch/i.test(msg)) {
    return new DataError('Keine Verbindung zum Server.', 'network', true)
  }
  return new DataError('Unerwarteter Fehler beim Laden der Daten.', 'unknown')
}
