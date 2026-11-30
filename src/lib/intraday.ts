// Tagesverläufe (intraday_series) in Diagrammpunkte umwandeln.
import type { IntradaySeriesRow } from '../types/db.ts'

export interface HourPoint {
  /** Stunden seit lokaler Mitternacht, 0–24 (Mitte des Zeitfensters). */
  x: number
  y: number | null
}

/**
 * Wandelt eine Intraday-Zeile in Punkte (x in Stunden 0–24) um.
 * `scale` teilt die Werte (Stress: 100, weil die Reihe round(score·100) speichert → Skala 0–3).
 * `until` (Stunden) schneidet die Reihe ab (z. B. aktuelle Tageszeit).
 */
export function intradayPoints(row: IntradaySeriesRow | undefined | null, scale = 1, until = 24): HourPoint[] {
  if (!row) return []
  const stepH = row.step_sec / 3600
  const out: HourPoint[] = []
  for (let i = 0; i < row.values.length; i++) {
    const x = i * stepH + stepH / 2
    if (x > until) break
    const v = row.values[i]
    out.push({ x, y: typeof v === 'number' ? v / scale : null })
  }
  return out
}

/** Zeile einer Metrik aus der Liste von `getIntraday(date)` heraussuchen. */
export function pickIntraday(
  rows: readonly IntradaySeriesRow[] | null | undefined,
  metric: IntradaySeriesRow['metric'],
): IntradaySeriesRow | undefined {
  return rows?.find((r) => r.metric === metric)
}

/** Teilreihe im Zeitfenster [fromHour, toHour] (z. B. für Aktivitäten). */
export function sliceHours(points: readonly HourPoint[], fromHour: number, toHour: number): HourPoint[] {
  return points.filter((p) => p.x >= fromHour && p.x <= toHour)
}
