// Demo-Datenquelle: deterministische Beispieldaten (demoGenerator.ts), Schreibaktionen nur im Speicher.
// Kein Netzwerkzugriff, supabase-js wird nicht geladen.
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
import { todayISO } from '../lib/dates.ts'
import { eventOverlaps } from '../lib/eventTypes.ts'
import { DataError, type DataSource } from './DataSource.ts'
import { DEMO_USER_ID, generateDemo, type DemoDataset } from './demoGenerator.ts'

const delay = <T>(v: T): Promise<T> => new Promise((res) => setTimeout(() => res(v), 12))

export class DemoSource implements DataSource {
  isDemo = true
  private data: DemoDataset
  private settings: SettingsRow
  private questions: JournalQuestionRow[]
  private entries: JournalEntryRow[]
  private events: EventRow[]

  constructor(anchor: ISODate = todayISO()) {
    this.data = generateDemo(anchor)
    this.settings = { ...this.data.settings }
    this.questions = this.data.questions.map((q) => ({ ...q }))
    this.entries = this.data.entries.map((e) => ({ ...e }))
    this.events = this.data.events.map((e) => ({ ...e }))
  }

  getSession(): Promise<{ email: string }> {
    return delay({ email: 'demo@puls.local' })
  }
  signIn(): Promise<void> {
    return delay(undefined)
  }
  signOut(): Promise<void> {
    return delay(undefined)
  }

  getDailyRange(from: ISODate, to: ISODate): Promise<DailyMetricsRow[]> {
    return delay(this.data.daily.filter((r) => r.date >= from && r.date <= to))
  }
  getIntraday(date: ISODate): Promise<IntradaySeriesRow[]> {
    return delay(this.data.intraday.filter((r) => r.date === date))
  }
  getActivities(from: ISODate, to: ISODate): Promise<ActivityRow[]> {
    return delay(this.data.activities.filter((a) => a.date >= from && a.date <= to))
  }
  getActivity(id: number): Promise<ActivityRow | null> {
    return delay(this.data.activities.find((a) => a.garmin_activity_id === id) ?? null)
  }

  getSettings(): Promise<SettingsRow | null> {
    return delay({ ...this.settings })
  }
  saveSettings(patch: Partial<SettingsRow>): Promise<void> {
    this.settings = { ...this.settings, ...patch, user_id: DEMO_USER_ID, updated_at: new Date().toISOString() }
    return delay(undefined)
  }

  getJournalQuestions(): Promise<JournalQuestionRow[]> {
    return delay([...this.questions].sort((a, b) => a.sort - b.sort))
  }
  upsertJournalQuestion(q: Partial<JournalQuestionRow>): Promise<void> {
    const idx = q.id ? this.questions.findIndex((x) => x.id === q.id) : -1
    if (idx >= 0) {
      this.questions[idx] = { ...this.questions[idx], ...q, user_id: DEMO_USER_ID }
    } else {
      const text = (q.text ?? '').trim()
      if (!text) return Promise.reject(new DataError('Bitte einen Fragetext eingeben.', 'validation'))
      this.questions.push({
        id: q.id ?? `demo-q-${Date.now().toString(36)}`,
        user_id: DEMO_USER_ID,
        key: q.key ?? `custom_${Date.now().toString(36)}`,
        text,
        active: q.active ?? true,
        sort: q.sort ?? this.questions.length,
        created_at: new Date().toISOString(),
      })
    }
    return delay(undefined)
  }
  getJournalEntries(from: ISODate, to: ISODate): Promise<JournalEntryRow[]> {
    return delay(this.entries.filter((e) => e.date >= from && e.date <= to))
  }
  setJournalAnswer(date: ISODate, questionId: string, answer: boolean | null): Promise<void> {
    this.entries = this.entries.filter((e) => !(e.date === date && e.question_id === questionId))
    if (answer !== null) {
      this.entries.push({ user_id: DEMO_USER_ID, date, question_id: questionId, answer, updated_at: new Date().toISOString() })
    }
    return delay(undefined)
  }
  getJournalImpacts(): Promise<JournalImpactRow[]> {
    return delay(this.data.impacts.map((i) => ({ ...i })))
  }

  getEvents(from?: ISODate, to?: ISODate): Promise<EventRow[]> {
    const lo = from ?? '0000-01-01'
    const hi = to ?? '9999-12-31'
    return delay(this.events.filter((e) => eventOverlaps(e, lo, hi)).sort((a, b) => (a.start_date < b.start_date ? -1 : 1)))
  }
  saveEvent(e: Partial<EventRow>): Promise<void> {
    const label = (e.label ?? '').trim()
    if (!e.id && (!label || !e.start_date)) return Promise.reject(new DataError('Bitte Bezeichnung und Startdatum angeben.', 'validation'))
    if (label.length > 60) return Promise.reject(new DataError('Die Bezeichnung darf höchstens 60 Zeichen lang sein.', 'validation'))
    if (e.start_date && e.end_date && e.end_date < e.start_date) {
      return Promise.reject(new DataError('Das Ende liegt vor dem Start.', 'validation'))
    }
    const idx = e.id ? this.events.findIndex((x) => x.id === e.id) : -1
    if (idx >= 0) {
      this.events[idx] = { ...this.events[idx], ...e, user_id: DEMO_USER_ID }
    } else {
      this.events.push({
        id: e.id ?? `demo-e-${Date.now().toString(36)}`,
        user_id: DEMO_USER_ID,
        start_date: e.start_date as ISODate,
        end_date: e.end_date ?? null,
        type: e.type ?? 'other',
        label,
        note: e.note ?? null,
        created_at: new Date().toISOString(),
      })
    }
    return delay(undefined)
  }
  deleteEvent(id: string): Promise<void> {
    this.events = this.events.filter((e) => e.id !== id)
    return delay(undefined)
  }

  getLatestSyncRuns(limit: number): Promise<SyncRunRow[]> {
    return delay(this.data.syncRuns.slice(0, limit))
  }
  getSyncState(): Promise<SyncStateRow | null> {
    return delay({ ...this.data.syncState })
  }
  getLatestProbe(): Promise<ProbeDumpRow | null> {
    return delay({ ...this.data.probe })
  }
}
