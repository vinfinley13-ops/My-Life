// Formatierung (de-DE). Fehlende Werte (null/undefined/NaN) werden immer als "–" dargestellt, nie als 0.
import type { ISODate, ISODateTime, TimeOfDay } from '../types/db.ts'
import { diffDays, getAppTimeZone, parseISODate, todayISO, weekdayIndex } from './dates.ts'

export const DASH = '–'

const WEEKDAYS_SHORT = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']
const WEEKDAYS_LONG = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag']
const MONTHS_LONG = [
  'Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember',
]
const MONTHS_SHORT = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez']

const nfCache = new Map<string, Intl.NumberFormat>()
function nf(min: number, max: number, sign = false): Intl.NumberFormat {
  const key = `${min}-${max}-${sign}`
  let f = nfCache.get(key)
  if (!f) {
    f = new Intl.NumberFormat('de-DE', {
      minimumFractionDigits: min,
      maximumFractionDigits: max,
      signDisplay: sign ? 'exceptZero' : 'auto',
    })
    nfCache.set(key, f)
  }
  return f
}

export function isNum(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v)
}

/** Zahl mit Dezimalkomma und fester Nachkommastellenzahl: fmtNum(12.34, 1) → "12,3". null → "–". */
export function fmtNum(v: number | null | undefined, digits = 0): string {
  return isNum(v) ? nf(digits, digits).format(v) : DASH
}
/** Wie fmtNum, aber mit Vorzeichen: fmtSigned(4) → "+4", fmtSigned(-0.5, 1) → "-0,5". */
export function fmtSigned(v: number | null | undefined, digits = 0): string {
  return isNum(v) ? nf(digits, digits, true).format(v) : DASH
}
export const fmtInt = (v: number | null | undefined): string => fmtNum(v, 0)
export const fmt1 = (v: number | null | undefined): string => fmtNum(v, 1)
/** Prozent: fmtPct(82) → "82 %". */
export function fmtPct(v: number | null | undefined, digits = 0): string {
  return isNum(v) ? `${fmtNum(v, digits)} %` : DASH
}
/** Wert mit Einheit: fmtUnit(54, 'bpm') → "54 bpm". */
export function fmtUnit(v: number | null | undefined, unit: string, digits = 0): string {
  return isNum(v) ? `${fmtNum(v, digits)} ${unit}` : DASH
}
/** Strain mit einer Nachkommastelle: "12,4". */
export const fmtStrain = (v: number | null | undefined): string => fmtNum(v, 1)
/** Strain-Zielkorridor: fmtRange(10.5, 13.5, 1) → "10,5–13,5". */
export function fmtRange(a: number | null | undefined, b: number | null | undefined, digits = 0): string {
  return isNum(a) && isNum(b) ? `${fmtNum(a, digits)}–${fmtNum(b, digits)}` : DASH
}
/** Strecke in Metern → "10,4 km" (unter 1 km "850 m"). */
export function fmtDistance(m: number | null | undefined): string {
  if (!isNum(m)) return DASH
  return m < 1000 ? `${fmtNum(m, 0)} m` : `${fmtNum(m / 1000, 1)} km`
}

/** Dauer in Minuten als "7:12 h". */
export function fmtDuration(min: number | null | undefined): string {
  if (!isNum(min)) return DASH
  const total = Math.round(min)
  const sign = total < 0 ? '-' : ''
  const a = Math.abs(total)
  return `${sign}${Math.floor(a / 60)}:${String(a % 60).padStart(2, '0')} h`
}
/** Kurze Dauer in Minuten: unter 60 → "45 min", sonst "1:05 h". */
export function fmtDurationShort(min: number | null | undefined): string {
  if (!isNum(min)) return DASH
  return Math.round(min) < 60 ? `${Math.round(min)} min` : fmtDuration(min)
}
/** Dauer in Sekunden (Aktivitäten): "52 min" / "1:05 h". */
export function fmtDurationSec(sec: number | null | undefined): string {
  return isNum(sec) ? fmtDurationShort(sec / 60) : DASH
}
/** Minuten mit Einheit "min": "37 min". */
export function fmtMinutes(min: number | null | undefined): string {
  return isNum(min) ? `${fmtNum(min, 0)} min` : DASH
}

/** "22:15:00" → "22:15" (Spalte `time`). */
export function fmtTimeOfDay(t: TimeOfDay | null | undefined): string {
  if (!t) return DASH
  const m = /^(\d{1,2}):(\d{2})/.exec(t)
  return m ? `${m[1].padStart(2, '0')}:${m[2]}` : DASH
}

const timeFmts = new Map<string, Intl.DateTimeFormat>()
/** ISO-Zeitstempel → lokale Uhrzeit "22:15" (24 h, App-Zeitzone). */
export function fmtTime(iso: ISODateTime | null | undefined): string {
  if (!iso) return DASH
  const ms = Date.parse(iso)
  if (!Number.isFinite(ms)) return DASH
  const tz = getAppTimeZone()
  let f = timeFmts.get(tz)
  if (!f) {
    f = new Intl.DateTimeFormat('de-DE', { timeZone: tz, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    timeFmts.set(tz, f)
  }
  return f.format(new Date(ms))
}

export const fmtWeekdayShort = (d: ISODate): string => WEEKDAYS_SHORT[weekdayIndex(d)]
export const fmtWeekdayLong = (d: ISODate): string => WEEKDAYS_LONG[weekdayIndex(d)]
export const WEEKDAY_LABELS_SHORT: readonly string[] = WEEKDAYS_SHORT
export const monthName = (m: number): string => MONTHS_LONG[m - 1]

/** "24.11." */
export function fmtDayMonth(d: ISODate): string {
  const p = parseISODate(d)
  return `${String(p.d).padStart(2, '0')}.${String(p.m).padStart(2, '0')}.`
}
/** "Mo., 24.11." */
export function fmtDateShort(d: ISODate): string {
  return `${fmtWeekdayShort(d)}., ${fmtDayMonth(d)}`
}
/** "24.11.2026" */
export function fmtDateNumeric(d: ISODate): string {
  const p = parseISODate(d)
  return `${String(p.d).padStart(2, '0')}.${String(p.m).padStart(2, '0')}.${p.y}`
}
/** "Montag, 24. November 2026" */
export function fmtDateLong(d: ISODate): string {
  const p = parseISODate(d)
  return `${fmtWeekdayLong(d)}, ${p.d}. ${MONTHS_LONG[p.m - 1]} ${p.y}`
}
/** "November 2026" */
export function fmtMonthYear(d: ISODate): string {
  const p = parseISODate(d)
  return `${MONTHS_LONG[p.m - 1]} ${p.y}`
}
/** "Nov" */
export function fmtMonthShort(d: ISODate): string {
  return MONTHS_SHORT[parseISODate(d).m - 1]
}
/** "Heute", "Gestern", "Morgen", sonst "Mo., 24.11.". */
export function fmtDayLabel(d: ISODate, today: ISODate = todayISO()): string {
  const diff = diffDays(today, d)
  if (diff === 0) return 'Heute'
  if (diff === -1) return 'Gestern'
  if (diff === 1) return 'Morgen'
  return fmtDateShort(d)
}
/** Zeitraum: "24.–26.11." oder "28.11.–02.12.". */
export function fmtDateRange(from: ISODate, to: ISODate | null | undefined): string {
  if (!to || to === from) return fmtDayMonth(from)
  const a = parseISODate(from)
  const b = parseISODate(to)
  if (a.m === b.m && a.y === b.y) return `${String(a.d).padStart(2, '0')}.–${fmtDayMonth(to)}`
  return `${fmtDayMonth(from)}–${fmtDayMonth(to)}`
}
/** Relative Tagesangabe zu `from` aus Sicht von `ref`: "heute", "morgen", "in 2 Tagen", "gestern", "vor 3 Tagen". */
export function fmtDaysRelative(d: ISODate, ref: ISODate = todayISO()): string {
  const n = diffDays(ref, d)
  if (n === 0) return 'heute'
  if (n === 1) return 'morgen'
  if (n === -1) return 'gestern'
  return n > 0 ? `in ${n} Tagen` : `vor ${-n} Tagen`
}
/** Relative Zeitangabe: "gerade eben", "vor 12 Min.", "vor 3 Std.", "vor 2 Tagen". */
export function fmtAgo(iso: ISODateTime | null | undefined, nowMs: number = Date.now()): string {
  if (!iso) return DASH
  const ms = Date.parse(iso)
  if (!Number.isFinite(ms)) return DASH
  const min = Math.floor((nowMs - ms) / 60000)
  if (min < 1) return 'gerade eben'
  if (min < 60) return `vor ${min} Min.`
  const h = Math.floor(min / 60)
  if (h < 48) return `vor ${h} Std.`
  return `vor ${Math.floor(h / 24)} Tagen`
}
/** Stunden seit einem Zeitstempel (ganzzahlig abgerundet). */
export function hoursSince(iso: ISODateTime, nowMs: number = Date.now()): number {
  return Math.floor((nowMs - Date.parse(iso)) / 3600000)
}
/** "Mo., 24.11., 22:15" für Zeitstempel (z. B. Sync-Läufe, Aktivitäten). */
export function fmtDateTime(iso: ISODateTime | null | undefined): string {
  if (!iso) return DASH
  const ms = Date.parse(iso)
  if (!Number.isFinite(ms)) return DASH
  const day = todayISO(ms, getAppTimeZone())
  return `${fmtDateShort(day)}, ${fmtTime(iso)}`
}
