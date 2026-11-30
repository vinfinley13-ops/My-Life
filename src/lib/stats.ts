// Kleine Statistik- und Reihenhelfer für Diagramme (null-sicher).
import type { DailyMetricsRow, ISODate } from '../types/db.ts'
import { daysBetween } from './dates.ts'

export interface DayPoint {
  x: ISODate
  y: number | null
}

const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)

/** Mittelwert der Nicht-null-Werte; ohne Werte null. */
export function mean(values: ReadonlyArray<number | null | undefined>): number | null {
  const v = values.filter(isNum)
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null
}
/** Stichproben-Standardabweichung (n−1); unter 2 Werten null. */
export function sd(values: ReadonlyArray<number | null | undefined>): number | null {
  const v = values.filter(isNum)
  if (v.length < 2) return null
  const m = v.reduce((a, b) => a + b, 0) / v.length
  return Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / (v.length - 1))
}
export function sum(values: ReadonlyArray<number | null | undefined>): number {
  return values.filter(isNum).reduce((a, b) => a + b, 0)
}
export function minOf(values: ReadonlyArray<number | null | undefined>): number | null {
  const v = values.filter(isNum)
  return v.length ? Math.min(...v) : null
}
export function maxOf(values: ReadonlyArray<number | null | undefined>): number | null {
  const v = values.filter(isNum)
  return v.length ? Math.max(...v) : null
}
export function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v))
}

/** Zeilen nach Datum indizieren. */
export function byDate<T extends { date: ISODate }>(rows: readonly T[]): Map<ISODate, T> {
  return new Map(rows.map((r) => [r.date, r]))
}

/**
 * Eine Tagesreihe aus DailyMetricsRow[]: genau ein Punkt je Kalendertag von `from` bis `to`,
 * fehlende Tage oder Werte → y = null (Lücke im Diagramm).
 */
export function dailySeries(
  rows: readonly DailyMetricsRow[],
  from: ISODate,
  to: ISODate,
  pick: (r: DailyMetricsRow) => number | null | undefined,
): DayPoint[] {
  const map = byDate(rows)
  return daysBetween(from, to).map((x) => {
    const r = map.get(x)
    const v = r ? pick(r) : null
    return { x, y: isNum(v) ? v : null }
  })
}

/**
 * Gleitender Mittelwert über `window` Punkte (inklusive aktuellem). Ein Punkt hat nur dann einen Wert,
 * wenn der Originalpunkt einen hat (Lücken bleiben Lücken) und mindestens `minCount` Werte im Fenster liegen.
 */
export function movingAverage(points: readonly DayPoint[], window = 7, minCount = 3): DayPoint[] {
  return points.map((p, i) => {
    if (!isNum(p.y)) return { x: p.x, y: null }
    const vals = points.slice(Math.max(0, i - window + 1), i + 1).map((q) => q.y).filter(isNum)
    return { x: p.x, y: vals.length >= minCount ? vals.reduce((a, b) => a + b, 0) / vals.length : null }
  })
}

/** Letzter Nicht-null-Wert einer Reihe. */
export function lastValue(points: readonly DayPoint[]): number | null {
  for (let i = points.length - 1; i >= 0; i--) if (isNum(points[i].y)) return points[i].y
  return null
}
