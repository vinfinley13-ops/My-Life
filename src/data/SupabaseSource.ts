// Echte Datenquelle: Supabase (Postgres + Auth) mit Anon-Key und Login-JWT. RLS schützt die Daten.
// Geschrieben wird nur dort, wo die Policies es erlauben: settings, journal_questions, journal_entries, events.
// Alles Berechnete (daily_metrics, intraday_series, activities, journal_impacts, sync_*) ist nur lesbar.
// supabase-js wird erst bei der ersten Nutzung geladen und nie im Demo-Modus.
import type { SupabaseClient } from '@supabase/supabase-js'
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
import { isISODate } from '../lib/dates.ts'
import { DataError, toDataError, type DataSource } from './DataSource.ts'

export interface SupabaseConfig {
  url: string
  anonKey: string
}

/** Liest URL und Anon-Key aus VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY (öffentliche Werte). */
export function getSupabaseConfig(): SupabaseConfig | null {
  const url = import.meta.env.VITE_SUPABASE_URL?.trim()
  const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY?.trim()
  return url && anonKey ? { url, anonKey } : null
}
export const isSupabaseConfigured = (): boolean => getSupabaseConfig() !== null

interface PgError {
  message?: string
  code?: string
  details?: string | null
}
interface PgResult<T> {
  data: T | null
  error: PgError | null
  status: number
}

function isFetchFailure(msg: string): boolean {
  return /failed to fetch|networkerror|load failed|network request failed|fetch failed/i.test(msg)
}

/** PostgREST-/Netzfehler in deutschen DataError umwandeln. */
function mapError(error: PgError, status: number, write: boolean): DataError {
  const msg = error.message ?? ''
  if (isFetchFailure(msg) || status === 0) return new DataError('Keine Verbindung zum Server.', 'network', true)
  if (status === 401 || /jwt|not authenticated/i.test(msg) || error.code === 'PGRST301') {
    return new DataError('Sitzung abgelaufen. Bitte neu anmelden.', 'auth')
  }
  if (status === 403 || error.code === '42501') {
    return new DataError('Keine Berechtigung für diese Aktion.', 'permission')
  }
  if (status >= 500) return new DataError(`Der Server meldet einen Fehler (HTTP ${status}).`, 'network', true)
  if (error.code === '23505') return new DataError('Dieser Eintrag existiert bereits.', 'validation')
  if (error.code === '23514' || error.code === '22P02' || error.code === '22007') {
    return new DataError('Ungültiger Wert.', 'validation')
  }
  return new DataError(write ? 'Speichern fehlgeschlagen.' : 'Daten konnten nicht geladen werden.', 'unknown')
}

export class SupabaseSource implements DataSource {
  isDemo = false
  private cfg: SupabaseConfig
  private clientPromise: Promise<SupabaseClient> | null = null

  constructor(cfg: SupabaseConfig) {
    this.cfg = cfg
  }

  private client(): Promise<SupabaseClient> {
    if (!this.clientPromise) {
      this.clientPromise = import('@supabase/supabase-js').then(({ createClient }) =>
        createClient(this.cfg.url, this.cfg.anonKey, { auth: { persistSession: true, autoRefreshToken: true } }),
      )
    }
    return this.clientPromise
  }

  /** Abfrage ausführen und Fehler deutsch melden. */
  private async run<T>(build: (c: SupabaseClient) => PromiseLike<PgResult<T>>, write = false): Promise<T | null> {
    try {
      const c = await this.client()
      const res = await build(c)
      if (res.error) throw mapError(res.error, res.status, write)
      return res.data
    } catch (e) {
      throw toDataError(e)
    }
  }

  private async userId(): Promise<string> {
    const c = await this.client()
    const { data } = await c.auth.getSession()
    const id = data.session?.user.id
    if (!id) throw new DataError('Sitzung abgelaufen. Bitte neu anmelden.', 'auth')
    return id
  }

  // ---------- Auth ----------
  async getSession(): Promise<{ email: string } | null> {
    try {
      const c = await this.client()
      const { data, error } = await c.auth.getSession()
      if (error || !data.session) return null
      return { email: data.session.user.email ?? '' }
    } catch {
      return null
    }
  }
  async signIn(email: string, password: string): Promise<void> {
    let c: SupabaseClient
    try {
      c = await this.client()
    } catch {
      throw new DataError('Anmeldung nicht möglich: Supabase konnte nicht geladen werden.', 'network')
    }
    try {
      const { error } = await c.auth.signInWithPassword({ email: email.trim(), password })
      if (!error) return
      if (isFetchFailure(error.message)) throw new DataError('Keine Verbindung zum Server.', 'network', true)
      if (error.status === 429) throw new DataError('Zu viele Versuche. Bitte kurz warten.', 'unknown')
      if (error.status === 400 || /invalid login|invalid_credentials/i.test(`${error.code ?? ''} ${error.message}`)) {
        throw new DataError('E-Mail oder Passwort falsch.', 'auth')
      }
      throw new DataError('Anmeldung fehlgeschlagen.', 'unknown')
    } catch (e) {
      throw toDataError(e)
    }
  }
  async signOut(): Promise<void> {
    try {
      const c = await this.client()
      await c.auth.signOut()
    } catch {
      /* lokal ist die Sitzung trotzdem beendet */
    }
  }

  // ---------- nur lesen (Ergebnisse des Syncs) ----------
  async getDailyRange(from: ISODate, to: ISODate): Promise<DailyMetricsRow[]> {
    const rows = await this.run<DailyMetricsRow[]>((c) =>
      c.from('daily_metrics').select('*').gte('date', from).lte('date', to).order('date', { ascending: true }).limit(1000),
    )
    return rows ?? []
  }
  async getIntraday(date: ISODate): Promise<IntradaySeriesRow[]> {
    const rows = await this.run<IntradaySeriesRow[]>((c) => c.from('intraday_series').select('*').eq('date', date))
    return rows ?? []
  }
  async getActivities(from: ISODate, to: ISODate): Promise<ActivityRow[]> {
    const rows = await this.run<ActivityRow[]>((c) =>
      c.from('activities').select('*').gte('date', from).lte('date', to).order('start_at', { ascending: false }).limit(1000),
    )
    return rows ?? []
  }
  async getActivity(id: number): Promise<ActivityRow | null> {
    return this.run<ActivityRow>((c) => c.from('activities').select('*').eq('garmin_activity_id', id).maybeSingle())
  }
  async getJournalImpacts(): Promise<JournalImpactRow[]> {
    const rows = await this.run<JournalImpactRow[]>((c) => c.from('journal_impacts').select('*'))
    return rows ?? []
  }
  async getLatestSyncRuns(limit: number): Promise<SyncRunRow[]> {
    const rows = await this.run<SyncRunRow[]>((c) =>
      c.from('sync_runs').select('*').order('started_at', { ascending: false }).limit(Math.max(1, limit)),
    )
    return rows ?? []
  }
  async getSyncState(): Promise<SyncStateRow | null> {
    return this.run<SyncStateRow>((c) => c.from('sync_state').select('*').maybeSingle())
  }
  async getLatestProbe(): Promise<ProbeDumpRow | null> {
    const rows = await this.run<ProbeDumpRow[]>((c) =>
      c.from('probe_dumps').select('*').order('created_at', { ascending: false }).limit(1),
    )
    return rows && rows.length ? rows[0] : null
  }

  // ---------- Einstellungen ----------
  async getSettings(): Promise<SettingsRow | null> {
    return this.run<SettingsRow>((c) => c.from('settings').select('*').maybeSingle())
  }
  async saveSettings(patch: Partial<SettingsRow>): Promise<void> {
    const user_id = await this.userId()
    // updated_at pflegt der Trigger; user_id kommt immer aus der Sitzung.
    const rest: Partial<SettingsRow> = { ...patch }
    delete rest.updated_at
    delete rest.user_id
    await this.run((c) => c.from('settings').upsert({ ...rest, user_id }, { onConflict: 'user_id' }), true)
  }

  // ---------- Journal ----------
  async getJournalQuestions(): Promise<JournalQuestionRow[]> {
    const rows = await this.run<JournalQuestionRow[]>((c) =>
      c.from('journal_questions').select('*').order('sort', { ascending: true }).order('created_at', { ascending: true }),
    )
    return rows ?? []
  }
  async upsertJournalQuestion(q: Partial<JournalQuestionRow>): Promise<void> {
    if (q.id) {
      const patch: Partial<JournalQuestionRow> = {}
      if (q.text !== undefined) {
        const t = q.text.trim()
        if (!t) throw new DataError('Bitte einen Fragetext eingeben.', 'validation')
        patch.text = t
      }
      if (q.active !== undefined) patch.active = q.active
      if (q.sort !== undefined) patch.sort = q.sort
      await this.run((c) => c.from('journal_questions').update(patch).eq('id', q.id as string), true)
      return
    }
    const text = (q.text ?? '').trim()
    if (!text) throw new DataError('Bitte einen Fragetext eingeben.', 'validation')
    const user_id = await this.userId()
    await this.run(
      (c) =>
        c.from('journal_questions').insert({
          user_id,
          key: q.key ?? `custom_${Date.now().toString(36)}`,
          text,
          active: q.active ?? true,
          sort: q.sort ?? 100,
        }),
      true,
    )
  }
  async getJournalEntries(from: ISODate, to: ISODate): Promise<JournalEntryRow[]> {
    const rows = await this.run<JournalEntryRow[]>((c) =>
      c.from('journal_entries').select('*').gte('date', from).lte('date', to).limit(2000),
    )
    return rows ?? []
  }
  async setJournalAnswer(date: ISODate, questionId: string, answer: boolean | null): Promise<void> {
    if (answer === null) {
      await this.run((c) => c.from('journal_entries').delete().eq('date', date).eq('question_id', questionId), true)
      return
    }
    const user_id = await this.userId()
    await this.run(
      (c) =>
        c
          .from('journal_entries')
          .upsert({ user_id, date, question_id: questionId, answer }, { onConflict: 'user_id,date,question_id' }),
      true,
    )
  }

  // ---------- Ereignisse ----------
  async getEvents(from?: ISODate, to?: ISODate): Promise<EventRow[]> {
    if ((from && !isISODate(from)) || (to && !isISODate(to))) throw new DataError('Ungültiges Datum.', 'validation')
    const rows = await this.run<EventRow[]>((c) => {
      let q = c.from('events').select('*').order('start_date', { ascending: true })
      if (to) q = q.lte('start_date', to)
      if (from) q = q.or(`end_date.gte.${from},and(end_date.is.null,start_date.gte.${from})`)
      return q.limit(1000)
    })
    return rows ?? []
  }
  async saveEvent(e: Partial<EventRow>): Promise<void> {
    const payload: Partial<EventRow> = {}
    if (e.label !== undefined) {
      const label = e.label.trim()
      if (label.length < 1 || label.length > 60) throw new DataError('Die Bezeichnung muss 1 bis 60 Zeichen lang sein.', 'validation')
      payload.label = label
    }
    if (e.type !== undefined) payload.type = e.type
    if (e.start_date !== undefined) payload.start_date = e.start_date
    if (e.end_date !== undefined) payload.end_date = e.end_date
    if (e.note !== undefined) payload.note = e.note && e.note.trim() ? e.note.trim() : null
    if (payload.start_date && payload.end_date && payload.end_date < payload.start_date) {
      throw new DataError('Das Ende liegt vor dem Start.', 'validation')
    }
    if (e.id) {
      await this.run((c) => c.from('events').update(payload).eq('id', e.id as string), true)
      return
    }
    if (!payload.label || !payload.start_date) throw new DataError('Bitte Bezeichnung und Startdatum angeben.', 'validation')
    const user_id = await this.userId()
    await this.run((c) => c.from('events').insert({ user_id, type: 'other', ...payload }), true)
  }
  async deleteEvent(id: string): Promise<void> {
    await this.run((c) => c.from('events').delete().eq('id', id), true)
  }
}
