// Reine Rechenhilfen für den Berichte-Bildschirm (ohne React, damit sie sich per Node prüfen lassen).
import type { DailyMetricsRow, ISODate } from '../types/db.ts'
import { addDays, addMonths, endOfMonth, endOfWeek, minutesOfDay, startOfMonth, startOfWeek } from '../lib/dates.ts'
import { fmtDateRange, fmtMonthYear } from '../lib/format.ts'
import { clamp, mean } from '../lib/stats.ts'

export type ReportMode = 'week' | 'month'

export interface Period {
  mode: ReportMode
  from: ISODate
  to: ISODate
  prevFrom: ISODate
  prevTo: ISODate
  title: string
  /** Anzahl Kalendertage des Zeitraums. */
  length: number
}

/** Zeitraum (Woche Mo–So oder Kalendermonat) um den Tag `anchor` samt Vorperiode. */
export function periodOf(mode: ReportMode, anchor: ISODate): Period {
  if (mode === 'week') {
    const from = startOfWeek(anchor)
    const to = endOfWeek(anchor)
    return {
      mode, from, to, prevFrom: addDays(from, -7), prevTo: addDays(from, -1),
      title: `${fmtDateRange(from, to)}${to.slice(0, 4)}`, length: 7,
    }
  }
  const from = startOfMonth(anchor)
  const to = endOfMonth(anchor)
  const prevFrom = startOfMonth(addMonths(from, -1))
  return { mode, from, to, prevFrom, prevTo: endOfMonth(prevFrom), title: fmtMonthYear(from), length: Number(to.slice(8, 10)) }
}

export const inRange = (r: { date: ISODate }, from: ISODate, to: ISODate): boolean => r.date >= from && r.date <= to

/** Mittelwert der Uhrzeiten (Minuten seit Mitternacht) rund um die Nacht: Werte werden relativ zu 12:00 gemittelt. */
export function meanClock(minutes: readonly number[]): number | null {
  if (!minutes.length) return null
  const shifted = minutes.map((m) => (m + 720) % 1440)
  const avg = shifted.reduce((a, b) => a + b, 0) / shifted.length
  return (Math.round(avg) + 720) % 1440
}
export function meanBedAndWake(rows: readonly DailyMetricsRow[]): { bed: number | null; wake: number | null } {
  const bed = rows.filter((r) => r.sleep_start).map((r) => minutesOfDay(r.sleep_start as string))
  const wake = rows.filter((r) => r.sleep_end).map((r) => minutesOfDay(r.sleep_end as string))
  return { bed: meanClock(bed), wake: meanClock(wake) }
}

export interface HealthspanPart {
  key: string
  label: string
  /** 0–1 */
  score: number
  detail: string
}

const f0 = new Intl.NumberFormat('de-DE', { maximumFractionDigits: 0 })
const f1 = new Intl.NumberFormat('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 })

/**
 * Teilwerte des Healthspan-Light aus den Tageszeilen der 30 Tage bis `endDate` (SPEC 5.8, gleiche Formeln wie der Sync).
 * Gibt null zurück, wenn weniger als 14 Tage mit Daten vorliegen. Fehlende Teilwerte werden weggelassen.
 */
export function healthspanParts(
  rows: readonly DailyMetricsRow[],
  endDate: ISODate,
  sex: 'male' | 'female',
): { parts: HealthspanPart[]; score: number | null; days: number } | null {
  const win = rows.filter((r) => inRange(r, addDays(endDate, -29), endDate))
  if (win.length < 14) return null
  const parts: HealthspanPart[] = []
  const asleep = win.map((r) => r.sleep_asleep_min).filter((v): v is number => v !== null)
  if (asleep.length) {
    const share = asleep.filter((v) => v >= 420 && v <= 540).length / asleep.length
    parts.push({ key: 'sleep', label: 'Schlafdauer 7–9 h', score: share, detail: `${f0.format(share * 100)} % der Nächte` })
  }
  const cons = mean(win.map((r) => r.sleep_consistency))
  if (cons !== null) parts.push({ key: 'consistency', label: 'Schlafkonsistenz', score: clamp((cons - 50) / 40, 0, 1), detail: `Ø ${f0.format(cons)} %` })
  const steps = mean(win.map((r) => r.steps))
  if (steps !== null) parts.push({ key: 'steps', label: 'Tagesschritte', score: clamp((steps - 2000) / 6000, 0, 1), detail: `Ø ${f0.format(steps)} pro Tag` })
  const withZones = win.filter((r) => r.zone_seconds && r.zone_seconds.length >= 6)
  if (withZones.length) {
    const weeks = win.length / 7
    const z13 = withZones.reduce((s, r) => s + (r.zone_seconds as number[]).slice(1, 4).reduce((a, b) => a + b, 0), 0) / 60 / weeks
    const z45 = withZones.reduce((s, r) => s + (r.zone_seconds as number[]).slice(4, 6).reduce((a, b) => a + b, 0), 0) / 60 / weeks
    parts.push({ key: 'zones13', label: 'Zeit in Zone 1–3', score: Math.min(1, z13 / 150), detail: `${f0.format(z13)} min pro Woche (Ziel 150)` })
    parts.push({ key: 'zones45', label: 'Zeit in Zone 4–5', score: Math.min(1, z45 / 75), detail: `${f0.format(z45)} min pro Woche (Ziel 75)` })
  }
  const rhr = mean(win.map((r) => r.resting_hr))
  if (rhr !== null) parts.push({ key: 'rhr', label: 'Ruhepuls', score: clamp((75 - rhr) / 25, 0, 1), detail: `Ø ${f0.format(rhr)} bpm` })
  const vo2 = mean(win.map((r) => r.vo2max))
  if (vo2 !== null) parts.push({ key: 'vo2', label: 'VO2max', score: clamp((vo2 - (sex === 'male' ? 35 : 30)) / 20, 0, 1), detail: `${f1.format(vo2)} ml/kg/min` })
  const score = parts.length >= 3 ? parts.reduce((s, p) => s + p.score, 0) / parts.length : null
  return { parts, score, days: win.length }
}
