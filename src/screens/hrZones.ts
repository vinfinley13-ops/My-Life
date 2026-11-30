// Herzfrequenzzonen in Schlägen pro Minute (für Zonenbänder im HF-Verlauf). Gleiche Annahmen wie sync/scoring.py (SPEC 5.3):
// HRR-Methode mit RHR_14 (Mittel des Ruhepulses D−13 … D) und HRmax (Einstellung → 208 − 0,7·Alter → 190).
import type { Band } from '../components/charts/types.ts'
import { mean } from '../lib/stats.ts'
import { HR_ZONE_BOUNDS_HRR, HR_ZONE_COLORS } from '../lib/zones.ts'
import type { DailyMetricsRow, ISODate, SettingsRow } from '../types/db.ts'
import { diffDays } from '../lib/dates.ts'

export interface HrZoneInfo {
  rhr: number
  hrMax: number
  /** HRmax stammt nicht aus den Einstellungen. */
  maxEstimated: boolean
  /** bpm-Grenzen der Zonen 1–5 (bei 50, 60, 70, 80, 90 % HRR). */
  bounds: number[]
}

export function hrZoneInfo(rows: readonly DailyMetricsRow[], date: ISODate, settings: SettingsRow | null): HrZoneInfo {
  const last14 = rows.filter((r) => diffDays(r.date, date) >= 0 && diffDays(r.date, date) <= 13).map((r) => r.resting_hr)
  const own = rows.find((r) => r.date === date)?.resting_hr ?? null
  const rhr = mean(last14) ?? own ?? 60
  let hrMax = 190
  let maxEstimated = true
  if (settings?.max_hr) {
    hrMax = settings.max_hr
    maxEstimated = false
  } else if (settings?.age) {
    hrMax = 208 - 0.7 * settings.age
  }
  const bounds = HR_ZONE_BOUNDS_HRR.map((f) => rhr + f * (hrMax - rhr))
  return { rhr, hrMax, maxEstimated, bounds }
}

const ZONE_BAND_OPACITY = [0.5, 0.3, 0.3, 0.26, 0.2, 0.16]

/** Hintergrundbänder der Zonen 0–5 für ein HF-Liniendiagramm mit y-Achse in bpm. */
export function hrZoneBands(info: HrZoneInfo, yMin: number, yMax: number): Band[] {
  const edges = [yMin, ...info.bounds, Math.max(yMax, info.hrMax)]
  return HR_ZONE_COLORS.map((color, z) => ({ from: edges[z], to: edges[z + 1], color, opacity: ZONE_BAND_OPACITY[z] }))
}
