// Datums- und Zeithilfen. Kalendertage sind immer ISO-Strings "YYYY-MM-DD" (lokales Datum in der App-Zeitzone,
// Standard Europe/Berlin = settings.timezone). Rechnen mit Tagen läuft über UTC-Mitternacht, daher keine Sommerzeit-Fehler.
import type { ISODate, ISODateTime, TimeOfDay } from '../types/db.ts'

const DEFAULT_TZ = 'Europe/Berlin'
let appTz = DEFAULT_TZ

/** Zeitzone der App setzen (aus settings.timezone). Ungültige Werte werden ignoriert. */
export function setAppTimeZone(tz: string | null | undefined): void {
  if (!tz) return
  try {
    new Intl.DateTimeFormat('de-DE', { timeZone: tz })
    appTz = tz
  } catch {
    /* ungültige Zeitzone: Standard behalten */
  }
}
export function getAppTimeZone(): string {
  return appTz
}

const pad2 = (n: number): string => String(n).padStart(2, '0')

const partsFormatters = new Map<string, Intl.DateTimeFormat>()
function partsFormatter(tz: string): Intl.DateTimeFormat {
  let f = partsFormatters.get(tz)
  if (!f) {
    f = new Intl.DateTimeFormat('en-CA', {
      timeZone: tz,
      hourCycle: 'h23',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    })
    partsFormatters.set(tz, f)
  }
  return f
}

interface Parts {
  y: number
  m: number
  d: number
  hh: number
  mm: number
  ss: number
}
function zonedParts(ms: number, tz: string): Parts {
  const out: Parts = { y: 0, m: 0, d: 0, hh: 0, mm: 0, ss: 0 }
  for (const p of partsFormatter(tz).formatToParts(new Date(ms))) {
    const v = Number(p.value)
    if (p.type === 'year') out.y = v
    else if (p.type === 'month') out.m = v
    else if (p.type === 'day') out.d = v
    else if (p.type === 'hour') out.hh = v % 24
    else if (p.type === 'minute') out.mm = v
    else if (p.type === 'second') out.ss = v
  }
  return out
}

/** Versatz der Zeitzone gegenüber UTC in Minuten zum Zeitpunkt `utcMs` (z. B. 60 oder 120 für Berlin). */
export function tzOffsetMinutes(utcMs: number, tz: string = appTz): number {
  const p = zonedParts(utcMs, tz)
  const asUtc = Date.UTC(p.y, p.m - 1, p.d, p.hh, p.mm, p.ss)
  return Math.round((asUtc - Math.floor(utcMs / 1000) * 1000) / 60000)
}

/** Heutiges Kalenderdatum in der App-Zeitzone. */
export function todayISO(nowMs: number = Date.now(), tz: string = appTz): ISODate {
  const p = zonedParts(nowMs, tz)
  return `${p.y}-${pad2(p.m)}-${pad2(p.d)}`
}

/** Minuten seit lokaler Mitternacht (jetzt). */
export function nowMinutesOfDay(nowMs: number = Date.now(), tz: string = appTz): number {
  const p = zonedParts(nowMs, tz)
  return p.hh * 60 + p.mm
}

export function isISODate(s: unknown): s is ISODate {
  if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false
  const [y, m, d] = s.split('-').map(Number)
  const t = new Date(Date.UTC(y, m - 1, d))
  return t.getUTCFullYear() === y && t.getUTCMonth() === m - 1 && t.getUTCDate() === d
}

export function parseISODate(s: ISODate): { y: number; m: number; d: number } {
  const [y, m, d] = s.slice(0, 10).split('-').map(Number)
  return { y, m, d }
}
export function makeISODate(y: number, m: number, d: number): ISODate {
  return `${y}-${pad2(m)}-${pad2(d)}`
}
function toUtcMs(s: ISODate): number {
  const { y, m, d } = parseISODate(s)
  return Date.UTC(y, m - 1, d)
}
function fromUtcMs(ms: number): ISODate {
  const t = new Date(ms)
  return makeISODate(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate())
}

export function addDays(s: ISODate, n: number): ISODate {
  return fromUtcMs(toUtcMs(s) + n * 86400000)
}
/** Anzahl Tage von a nach b (b − a), negativ wenn b vor a liegt. */
export function diffDays(a: ISODate, b: ISODate): number {
  return Math.round((toUtcMs(b) - toUtcMs(a)) / 86400000)
}
/** Alle Tage von `from` bis `to` einschließlich (leer, wenn to < from). */
export function daysBetween(from: ISODate, to: ISODate): ISODate[] {
  const n = diffDays(from, to)
  const out: ISODate[] = []
  for (let i = 0; i <= n; i++) out.push(addDays(from, i))
  return out
}
/** Wochentag, Montag = 0 … Sonntag = 6. */
export function weekdayIndex(s: ISODate): number {
  return (new Date(toUtcMs(s)).getUTCDay() + 6) % 7
}
export function startOfWeek(s: ISODate): ISODate {
  return addDays(s, -weekdayIndex(s))
}
export function endOfWeek(s: ISODate): ISODate {
  return addDays(startOfWeek(s), 6)
}
export function startOfMonth(s: ISODate): ISODate {
  const { y, m } = parseISODate(s)
  return makeISODate(y, m, 1)
}
export function endOfMonth(s: ISODate): ISODate {
  const { y, m } = parseISODate(s)
  return fromUtcMs(Date.UTC(y, m, 0))
}
/** Monat verschieben (Tag wird auf 1 gesetzt). */
export function addMonths(s: ISODate, n: number): ISODate {
  const { y, m } = parseISODate(s)
  return fromUtcMs(Date.UTC(y, m - 1 + n, 1))
}
export function minDate(a: ISODate, b: ISODate): ISODate {
  return a <= b ? a : b
}
export function maxDate(a: ISODate, b: ISODate): ISODate {
  return a >= b ? a : b
}

/** Lokales Kalenderdatum eines Zeitstempels (ISO, UTC) in der App-Zeitzone. */
export function isoDateOf(iso: ISODateTime, tz: string = appTz): ISODate {
  return todayISO(Date.parse(iso), tz)
}
/** Minuten seit lokaler Mitternacht eines Zeitstempels. */
export function minutesOfDay(iso: ISODateTime, tz: string = appTz): number {
  return nowMinutesOfDay(Date.parse(iso), tz)
}
/** Stunden (Dezimal, 0–24) seit lokaler Mitternacht von `date` – für x-Achsen von Tagesverläufen. */
export function hoursSinceLocalMidnight(iso: ISODateTime, date: ISODate, tz: string = appTz): number {
  const mid = Date.parse(zonedToISO(date, 0, tz))
  return (Date.parse(iso) - mid) / 3600000
}

/** Lokale Wanduhrzeit (Datum + Minuten seit Mitternacht) in einen UTC-ISO-Zeitstempel umrechnen. */
export function zonedToISO(date: ISODate, minutes: number, tz: string = appTz): ISODateTime {
  const naive = toUtcMs(date) + minutes * 60000
  let guess = naive - tzOffsetMinutes(naive, tz) * 60000
  guess = naive - tzOffsetMinutes(guess, tz) * 60000
  return new Date(guess).toISOString()
}

/** "22:15" oder "22:15:00" → 1335 Minuten. Ungültig → NaN. */
export function timeOfDayToMinutes(t: TimeOfDay): number {
  const m = /^(\d{1,2}):(\d{2})/.exec(t)
  if (!m) return NaN
  return Number(m[1]) * 60 + Number(m[2])
}
/** 1335 → "22:15:00" (Format der Spalte `time`). Wertebereich wird auf 0–1439 normalisiert. */
export function minutesToTimeOfDay(min: number): TimeOfDay {
  const v = ((Math.round(min) % 1440) + 1440) % 1440
  return `${pad2(Math.floor(v / 60))}:${pad2(v % 60)}:00`
}
