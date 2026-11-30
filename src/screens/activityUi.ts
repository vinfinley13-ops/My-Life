// Gemeinsame Hilfen für Aktivitäten-Bildschirme (Liste, Detail, Strain-Detail): Symbol, Name, Quelle der Zonen, Kalenderwoche.
import type { IconName } from '../components/Icon.tsx'
import { addDays, diffDays, makeISODate, parseISODate, startOfWeek } from '../lib/dates.ts'
import type { ActivityRow, ISODate } from '../types/db.ts'

interface TypeInfo {
  label: string
  icon: IconName
}

const TYPES: Record<string, TypeInfo> = {
  running: { label: 'Laufen', icon: 'run' },
  trail_running: { label: 'Trailrun', icon: 'run' },
  treadmill_running: { label: 'Laufband', icon: 'run' },
  walking: { label: 'Gehen', icon: 'run' },
  hiking: { label: 'Wandern', icon: 'run' },
  strength_training: { label: 'Krafttraining', icon: 'dumbbell' },
  soccer: { label: 'Fußball', icon: 'ball' },
  football: { label: 'Fußball', icon: 'ball' },
  cycling: { label: 'Radfahren', icon: 'bolt' },
  indoor_cycling: { label: 'Indoor-Radfahren', icon: 'bolt' },
  swimming: { label: 'Schwimmen', icon: 'bolt' },
  hiit: { label: 'HIIT', icon: 'flame' },
  cardio: { label: 'Cardio', icon: 'flame' },
  yoga: { label: 'Yoga', icon: 'moon' },
}

/** Symbol zu `type_key` (unbekannt → Blitz). */
export function activityIcon(typeKey: string | null | undefined): IconName {
  return (typeKey && TYPES[typeKey]?.icon) || 'bolt'
}
/** Deutsche Bezeichnung des Aktivitätstyps (unbekannt → "Aktivität"). */
export function activityTypeLabel(typeKey: string | null | undefined): string {
  return (typeKey && TYPES[typeKey]?.label) || 'Aktivität'
}
/** Anzeigename: Name aus Garmin, sonst Typ. */
export function activityName(a: Pick<ActivityRow, 'name' | 'type_key'>): string {
  return a.name?.trim() || activityTypeLabel(a.type_key)
}

/** Quelle der Zonenzeiten (SPEC 5.3) als verständlicher Text. */
export function zoneSourceText(src: ActivityRow['zone_source']): string {
  if (src === 'hr_series') return 'Aus dem Herzfrequenz-Tagesverlauf berechnet (Herzfrequenzreserve).'
  if (src === 'garmin_zones') return 'Aus den Zonenzeiten von Garmin übernommen (Näherung, kein HF-Verlauf gespeichert).'
  return 'Keine Zonendaten vorhanden.'
}
export function zoneSourceShort(src: ActivityRow['zone_source']): string {
  if (src === 'hr_series') return 'HF-Verlauf'
  if (src === 'garmin_zones') return 'Garmin-Zonen'
  return 'Keine'
}

/** ISO-Kalenderwoche (Donnerstags-Regel). */
export function isoWeek(d: ISODate): number {
  const thu = addDays(startOfWeek(d), 3)
  const jan1 = makeISODate(parseISODate(thu).y, 1, 1)
  return Math.floor(diffDays(jan1, thu) / 7) + 1
}
