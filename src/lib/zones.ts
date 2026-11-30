// Zonen, Farben und Beschriftungen für Recovery, Strain, Herzfrequenz, Schlafphasen, Stress, Health und Impacts.
// Farben sind CSS-Variablen aus styles/tokens.css (funktionieren in HTML und SVG).
import type { DataFlag, HealthStatus, ImpactCategory, RecoveryZone } from '../types/db.ts'

export const isNumber = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)

// ---------- Recovery ----------
export const RECOVERY_COLOR: Record<RecoveryZone, string> = {
  red: 'var(--rec-red)',
  yellow: 'var(--rec-yellow)',
  green: 'var(--rec-green)',
}
export const RECOVERY_ZONE_LABEL: Record<RecoveryZone, string> = { red: 'Rot', yellow: 'Gelb', green: 'Grün' }
export const NEUTRAL_COLOR = 'var(--text-3-spec)'

/** Recovery-Zone: 1–33 rot, 34–66 gelb, 67–99 grün (0 zählt als rot, 100 als grün). null → null. */
export function recoveryZone(value: number | null | undefined): RecoveryZone | null {
  if (!isNumber(value)) return null
  if (value <= 33) return 'red'
  if (value <= 66) return 'yellow'
  return 'green'
}
/** Farbe zu Recovery-Wert oder -Zone; null → neutrales Grau. */
export function recoveryColor(v: number | RecoveryZone | null | undefined): string {
  if (v === null || v === undefined) return NEUTRAL_COLOR
  const zone = typeof v === 'string' ? v : recoveryZone(v)
  return zone ? RECOVERY_COLOR[zone] : NEUTRAL_COLOR
}
/** Coaching-Satz je Recovery-Zone (Home, Coaching). */
export const RECOVERY_ZONE_TEXT: Record<RecoveryZone, string> = {
  green: 'Grün: Gute Voraussetzungen für eine harte Einheit.',
  yellow: 'Gelb: Moderat belasten.',
  red: 'Rot: Heute Erholung priorisieren.',
}
/** Kurzer Zustandssatz für die Recovery-Detailseite. */
export const RECOVERY_ZONE_STATE: Record<RecoveryZone, string> = {
  green: 'Gut erholt',
  yellow: 'Teilweise erholt',
  red: 'Wenig erholt',
}
/** Hintergrundbänder 1–33 / 34–66 / 67–99 für Recovery-Liniendiagramme (Props `bands`). */
export const RECOVERY_BANDS = [
  { from: 0, to: 33.5, color: 'var(--rec-red)', opacity: 0.1 },
  { from: 33.5, to: 66.5, color: 'var(--rec-yellow)', opacity: 0.1 },
  { from: 66.5, to: 100, color: 'var(--rec-green)', opacity: 0.1 },
]

// ---------- Strain ----------
export type StrainZone = 'light' | 'moderate' | 'high' | 'all_out'
export const STRAIN_ZONE_LABEL: Record<StrainZone, string> = {
  light: 'Leicht',
  moderate: 'Moderat',
  high: 'Hoch',
  all_out: 'All Out',
}
/** Strain-Zonen: Leicht 0–9, Moderat 10–13, Hoch 14–17, All Out 18–21 (Grenzen bei 10, 14, 18). */
export function strainZone(strain: number | null | undefined): StrainZone | null {
  if (!isNumber(strain)) return null
  if (strain < 10) return 'light'
  if (strain < 14) return 'moderate'
  if (strain < 18) return 'high'
  return 'all_out'
}
export function strainZoneLabel(strain: number | null | undefined): string {
  const z = strainZone(strain)
  return z ? STRAIN_ZONE_LABEL[z] : '–'
}
/** Untere Grenzen der Strain-Zonen, z. B. für Bänder in Diagrammen. */
export const STRAIN_ZONE_BOUNDS = [0, 10, 14, 18, 21] as const
export const STRAIN_COLOR = 'var(--strain)'
/** Hintergrundbänder der Strain-Zonen (Props `bands`). */
export const STRAIN_BANDS = [
  { from: 0, to: 10, color: 'var(--strain)', opacity: 0.04 },
  { from: 10, to: 14, color: 'var(--strain)', opacity: 0.09 },
  { from: 14, to: 18, color: 'var(--strain)', opacity: 0.15 },
  { from: 18, to: 21, color: 'var(--strain)', opacity: 0.22 },
]
/** Status relativ zum Strain-Zielkorridor. */
export type TargetStatus = 'below' | 'within' | 'above'
export function targetStatus(strain: number | null, low: number | null, high: number | null): TargetStatus | null {
  if (!isNumber(strain) || !isNumber(low) || !isNumber(high)) return null
  if (strain < low) return 'below'
  if (strain > high) return 'above'
  return 'within'
}
export const TARGET_STATUS_LABEL: Record<TargetStatus, string> = {
  below: 'Unter dem Ziel',
  within: 'Im Zielbereich',
  above: 'Über dem Ziel',
}

// ---------- Herzfrequenzzonen (zone_seconds[0..5], Zone 0 = unter 50 % HRR) ----------
export const HR_ZONE_COLORS: string[] = [
  'var(--zone-0)', 'var(--zone-1)', 'var(--zone-2)', 'var(--zone-3)', 'var(--zone-4)', 'var(--zone-5)',
]
export const HR_ZONE_LABELS: string[] = ['Zone 0', 'Zone 1', 'Zone 2', 'Zone 3', 'Zone 4', 'Zone 5']
/** Grenzen in % der Herzfrequenzreserve (eigene Annahme, SPEC 5.3). */
export const HR_ZONE_RANGES: string[] = ['< 50 %', '50–60 %', '60–70 %', '70–80 %', '80–90 %', '≥ 90 %']
/** Zonengrenzen als Anteil der HRR (für Bänder im HF-Verlauf): Zone 1 beginnt bei 0,5 usw. */
export const HR_ZONE_BOUNDS_HRR = [0.5, 0.6, 0.7, 0.8, 0.9] as const

// ---------- Schlaf ----------
export type SleepStage = 'awake' | 'light' | 'deep' | 'rem'
export const SLEEP_STAGE_COLOR: Record<SleepStage, string> = {
  awake: 'var(--sleep-awake)',
  light: 'var(--sleep-light)',
  deep: 'var(--sleep-deep)',
  rem: 'var(--sleep-rem)',
}
export const SLEEP_STAGE_LABEL: Record<SleepStage, string> = { awake: 'Wach', light: 'Leicht', deep: 'Tief', rem: 'REM' }
export const SLEEP_COLOR = 'var(--sleep)'

// ---------- Heatmap-Stufen (5 Stufen) ----------
const STRAIN_STEPS = ['var(--heat-strain-1)', 'var(--heat-strain-2)', 'var(--heat-strain-3)', 'var(--heat-strain-4)', 'var(--heat-strain-5)']
const SLEEP_STEPS = ['var(--heat-sleep-1)', 'var(--heat-sleep-2)', 'var(--heat-sleep-3)', 'var(--heat-sleep-4)', 'var(--heat-sleep-5)']
export const HEAT_EMPTY = 'var(--ring-track)'
/** Strain-Heatmap: Stufen an den Zonengrenzen (<6, 6–9,9, 10–13,9, 14–17,9, ≥18). */
export function strainHeatColor(v: number | null | undefined): string {
  if (!isNumber(v)) return HEAT_EMPTY
  return STRAIN_STEPS[v < 6 ? 0 : v < 10 ? 1 : v < 14 ? 2 : v < 18 ? 3 : 4]
}
/** Schlafleistungs-Heatmap: Stufen <50, 50–69, 70–84, 85–99, 100 %. */
export function sleepHeatColor(v: number | null | undefined): string {
  if (!isNumber(v)) return HEAT_EMPTY
  return SLEEP_STEPS[v < 50 ? 0 : v < 70 ? 1 : v < 85 ? 2 : v < 100 ? 3 : 4]
}
/** Recovery-Heatmap: Zonenfarben. */
export function recoveryHeatColor(v: number | null | undefined): string {
  return isNumber(v) ? recoveryColor(v) : HEAT_EMPTY
}

// ---------- Stress (0–3) ----------
export type StressLevel = 'low' | 'medium' | 'high'
export const STRESS_LEVEL_LABEL: Record<StressLevel, string> = { low: 'Niedrig', medium: 'Mittel', high: 'Hoch' }
/** 0–1 Niedrig, 1–2 Mittel, 2–3 Hoch. */
export function stressLevel(score: number | null | undefined): StressLevel | null {
  if (!isNumber(score)) return null
  return score < 1 ? 'low' : score < 2 ? 'medium' : 'high'
}
export function stressLevelLabel(score: number | null | undefined): string {
  const l = stressLevel(score)
  return l ? STRESS_LEVEL_LABEL[l] : '–'
}
export const STRESS_LEVEL_COLOR: Record<StressLevel, string> = {
  low: 'var(--rec-green)',
  medium: 'var(--rec-yellow)',
  high: 'var(--stress)',
}
export function stressColor(score: number | null | undefined): string {
  const l = stressLevel(score)
  return l ? STRESS_LEVEL_COLOR[l] : NEUTRAL_COLOR
}
/** Farbverlauf grün → orange entlang der Stress-Skala 0–3 (für `colorStops` von AreaChart/HalfGauge). */
export const STRESS_COLOR_STOPS = [
  { at: 0, color: 'var(--rec-green)' },
  { at: 1.5, color: 'var(--rec-yellow)' },
  { at: 3, color: 'var(--stress)' },
]

// ---------- Health-Monitor ----------
export const HEALTH_STATUS_COLOR: Record<HealthStatus, string> = {
  ok: 'var(--ok)',
  warn: 'var(--warn)',
  alert: 'var(--alert)',
  insufficient: 'var(--text-3)',
}
export const HEALTH_STATUS_LABEL: Record<HealthStatus, string> = {
  ok: 'Unauffällig',
  warn: 'Auffällig',
  alert: 'Deutlich auffällig',
  insufficient: 'Zu wenig Daten',
}
export const HEALTH_METRICS = [
  { key: 'hrv', label: 'HRV', unit: 'ms', digits: 0 },
  { key: 'resting_hr', label: 'Ruhepuls', unit: 'bpm', digits: 0 },
  { key: 'respiration', label: 'Atemfrequenz', unit: '/min', digits: 1 },
  { key: 'spo2', label: 'SpO2', unit: '%', digits: 0 },
] as const

// ---------- Journal-Impacts ----------
export const IMPACT_LABEL: Record<ImpactCategory, string> = {
  strong_pos: 'Deutlich positiv',
  slight_pos: 'Leicht positiv',
  none: 'Kein klarer Effekt',
  slight_neg: 'Leicht negativ',
  strong_neg: 'Deutlich negativ',
  insufficient: 'Noch zu wenig Daten',
}
export const IMPACT_COLOR: Record<ImpactCategory, string> = {
  strong_pos: 'var(--rec-green)',
  slight_pos: 'var(--rec-green)',
  none: 'var(--text-2)',
  slight_neg: 'var(--warn)',
  strong_neg: 'var(--alert)',
  insufficient: 'var(--text-3)',
}

// ---------- Datenflags ----------
export const DATA_FLAG_TEXT: Record<DataFlag, string> = {
  baseline_insufficient: 'Baseline wird aufgebaut',
  baseline_provisional: 'Vorläufig (Baseline noch kurz)',
  no_hrv: 'Ohne HRV berechnet',
  no_rhr: 'Ohne Ruhepuls berechnet',
  no_sleep: 'Keine Schlafdaten',
  awaiting_sleep: 'Wartet auf Schlafdaten',
  no_hr_series: 'Kein HF-Tagesverlauf',
  hr_series_sparse: 'HF-Tagesverlauf lückenhaft',
  no_stress_series: 'Kein Stressverlauf',
  sleep_stages_missing: 'Schlafphasen nicht verfügbar',
  max_hr_estimated: 'Max. Herzfrequenz geschätzt',
}
