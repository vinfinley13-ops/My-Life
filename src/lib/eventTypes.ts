// Ereignis-Typen: Beschriftung, Farbe und Hilfsfunktionen.
import type { EventRow, EventType, ISODate } from '../types/db.ts'
import { diffDays } from './dates.ts'
import { fmtDateRange, fmtDayMonth } from './format.ts'

export const EVENT_TYPES: readonly EventType[] = ['exam', 'competition', 'travel', 'illness', 'other']
export const EVENT_TYPE_LABEL: Record<EventType, string> = {
  exam: 'Klausur',
  competition: 'Wettkampf',
  travel: 'Reise',
  illness: 'Krankheit',
  other: 'Sonstiges',
}
export const EVENT_TYPE_COLOR: Record<EventType, string> = {
  exam: 'var(--event-exam)',
  competition: 'var(--event-competition)',
  travel: 'var(--event-travel)',
  illness: 'var(--event-illness)',
  other: 'var(--event-other)',
}

export const eventEnd = (e: EventRow): ISODate => e.end_date ?? e.start_date
/** Liegt der Tag innerhalb des Ereignisses? */
export const eventCoversDate = (e: EventRow, d: ISODate): boolean => e.start_date <= d && d <= eventEnd(e)
/** Überschneidet das Ereignis den Zeitraum [from, to]? */
export const eventOverlaps = (e: EventRow, from: ISODate, to: ISODate): boolean =>
  e.start_date <= to && eventEnd(e) >= from
/** "24.11." oder "24.–26.11." */
export const eventRangeText = (e: EventRow): string => fmtDateRange(e.start_date, e.end_date)

/** Relativer Text aus Sicht von `ref`: "heute", "in 2 Tagen", "vor 3 Tagen", "läuft bis 26.11.". */
export function eventRelativeText(e: EventRow, ref: ISODate): string {
  const end = eventEnd(e)
  if (e.start_date <= ref && ref <= end) {
    return e.start_date === end ? 'heute' : `läuft bis ${fmtDayMonth(end)}`
  }
  if (e.start_date > ref) {
    const n = diffDays(ref, e.start_date)
    return n === 1 ? 'morgen' : `in ${n} Tagen`
  }
  const n = diffDays(end, ref)
  return n === 1 ? 'gestern' : `vor ${n} Tagen`
}
