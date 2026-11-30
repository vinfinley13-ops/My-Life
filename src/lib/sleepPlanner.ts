// Schlafplaner: Bettzeit aus Weckzeit, Schlafbedarf, Ziel und Effizienz (SPEC 5.5).
// Identische Rechnung wie sync/scoring.py:
//   time_in_bed = need_min * goal_pct / 100 / eff;  bedtime = wake - time_in_bed, auf 5 min abgerundet (früher).
import type { ISODate, TimeOfDay } from '../types/db.ts'
import { minutesToTimeOfDay, timeOfDayToMinutes, weekdayIndex } from './dates.ts'

export interface SleepGoal {
  pct: 70 | 85 | 100
  label: string
  hint: string
}
/** Schlafziele des Planers (Anteil des Bedarfs). */
export const SLEEP_GOALS: readonly SleepGoal[] = [
  { pct: 100, label: 'Höchstleistung', hint: '100 % des Bedarfs' },
  { pct: 85, label: 'Leistung', hint: '85 % des Bedarfs' },
  { pct: 70, label: 'Erholt genug', hint: '70 % des Bedarfs' },
]

export const EFFICIENCY_DEFAULT = 0.9
export const EFFICIENCY_MIN = 0.8
export const EFFICIENCY_MAX = 0.98

export function clampEfficiency(e: number): number {
  return Math.min(EFFICIENCY_MAX, Math.max(EFFICIENCY_MIN, e))
}

/** Effizienz aus den letzten Nächten (Mittel der Werte 0–100, bis zu 14 jüngste Nicht-null-Werte), 0,80–0,98; Standard 0,90. */
export function efficiencyFromNights(efficiencies: ReadonlyArray<number | null | undefined>): number {
  const vals = efficiencies.filter((v): v is number => typeof v === 'number' && Number.isFinite(v)).slice(-14)
  if (!vals.length) return EFFICIENCY_DEFAULT
  const mean = vals.reduce((a, b) => a + b, 0) / vals.length
  return clampEfficiency(mean / 100)
}

/** Benötigte Zeit im Bett (Minuten) für Bedarf, Ziel (%) und Effizienz (0–1). */
export function timeInBedMin(needMin: number, goalPct: number, efficiency: number): number {
  return (needMin * goalPct) / 100 / efficiency
}

/** Bettzeit als Minuten seit Mitternacht (0–1439, Vielfaches von 5, nach unten = früher gerundet). */
export function bedtimeMinutes(wakeTime: TimeOfDay, needMin: number, goalPct: number, efficiency: number): number {
  const wake = timeOfDayToMinutes(wakeTime)
  const snapped = Math.floor((wake - timeInBedMin(needMin, goalPct, efficiency)) / 5) * 5
  return ((snapped % 1440) + 1440) % 1440
}

/** Bettzeit als "HH:MM" (24 h), z. B. bedtime("06:30", 480, 100, 0.92) → "21:45". */
export function bedtime(wakeTime: TimeOfDay, needMin: number, goalPct: number, efficiency: number): string {
  return minutesToTimeOfDay(bedtimeMinutes(wakeTime, needMin, goalPct, efficiency)).slice(0, 5)
}

/** Weckzeit für den Morgen `wakeDate`: Mo–Fr Werktags-Weckzeit, sonst Wochenende. */
export function wakeTimeFor(
  settings: { wake_time_weekday: TimeOfDay; wake_time_weekend: TimeOfDay },
  wakeDate: ISODate,
): TimeOfDay {
  return weekdayIndex(wakeDate) < 5 ? settings.wake_time_weekday : settings.wake_time_weekend
}

export interface PlannerResult {
  bedtime: string
  /** Ziel-Schlafzeit in Minuten (Bedarf × Ziel). */
  targetSleepMin: number
  timeInBedMin: number
}
export function planSleep(wakeTime: TimeOfDay, needMin: number, goalPct: number, efficiency: number): PlannerResult {
  return {
    bedtime: bedtime(wakeTime, needMin, goalPct, efficiency),
    targetSleepMin: Math.round((needMin * goalPct) / 100),
    timeInBedMin: Math.round(timeInBedMin(needMin, goalPct, efficiency)),
  }
}
