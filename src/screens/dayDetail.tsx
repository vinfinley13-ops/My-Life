// Gemeinsame Bausteine der Tages-Detailseiten Recovery, Strain und Schlaf (Route `#/<seite>/:date?`).
import { useCallback, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Card } from '../components/Card.tsx'
import { Chip } from '../components/Chip.tsx'
import { NoDataState } from '../components/EmptyState.tsx'
import { Icon } from '../components/Icon.tsx'
import { ScoringInfoSheet, type ScoringTopic } from '../components/ScoringInfo.tsx'
import { addDays, isISODate, todayISO } from '../lib/dates.ts'
import { fmtDayLabel, fmtDuration } from '../lib/format.ts'
import { DATA_FLAG_TEXT, HR_ZONE_COLORS, HR_ZONE_LABELS } from '../lib/zones.ts'
import type { DailyMetricsRow, DataFlag, ISODate } from '../types/db.ts'
import type { HrZoneInfo } from './hrZones.ts'
import './DayDetail.css'

/** Datum aus der Route (`:date?`, Standard heute). `setDate` navigiert (heute → Route ohne Datum). */
export function useDayRoute(base: 'recovery' | 'strain' | 'sleep') {
  const { date: param } = useParams()
  const navigate = useNavigate()
  const today = todayISO()
  const valid = param !== undefined && isISODate(param)
  const date: ISODate = valid ? param : today
  const setDate = useCallback(
    (d: ISODate) => navigate(d === todayISO() ? `/${base}` : `/${base}/${d}`),
    [navigate, base],
  )
  return { date, today, invalid: param !== undefined && !valid, setDate }
}

/** Info-Knopf im Seitenkopf, öffnet das Fenster "Wie wird das berechnet?" zum Thema. */
export function ScoringInfoButton({ topic }: { topic: ScoringTopic }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" className="iconbtn" aria-label="Wie wird das berechnet?" title="Wie wird das berechnet?" onClick={() => setOpen(true)}>
        <Icon name="info" />
      </button>
      <ScoringInfoSheet open={open} onClose={() => setOpen(false)} topic={topic} />
    </>
  )
}

/** Ungültiges Datum in der Adresse. */
export function InvalidDate({ setDate }: { setDate: (d: ISODate) => void }) {
  return (
    <Card>
      <p className="muted">Dieses Datum ist ungültig. Erwartet wird das Format JJJJ-MM-TT, z. B. 2026-11-24.</p>
      <div className="dd-actions">
        <button type="button" className="btn btn--secondary btn--sm" onClick={() => setDate(todayISO())}>Zu heute</button>
      </div>
    </Card>
  )
}

/**
 * Kein Datensatz für den gewählten Tag. `rows` = geladener Zeitraum (aufsteigend).
 * Leere Tabelle → Standard-Leerzustand; sonst Hinweis mit Sprung zum letzten Tag mit Daten.
 */
export function MissingDay({ date, today, rows, setDate }: { date: ISODate; today: ISODate; rows: readonly DailyMetricsRow[]; setDate: (d: ISODate) => void }) {
  if (date > today) {
    return (
      <Card>
        <p className="muted">Dieses Datum liegt in der Zukunft – dafür gibt es noch keine Daten.</p>
        <div className="dd-actions">
          <button type="button" className="btn btn--secondary btn--sm" onClick={() => setDate(today)}>Zu heute</button>
        </div>
      </Card>
    )
  }
  if (rows.length === 0 && date >= addDays(today, -1)) return <NoDataState />
  const latest = rows.length ? rows[rows.length - 1] : null
  return (
    <Card>
      <p className="muted">
        {date === today
          ? 'Für heute liegen noch keine Daten vor. Der Sync läuft mehrmals täglich.'
          : `Für ${fmtDayLabel(date, today)} liegen keine Daten vor.`}
      </p>
      <div className="dd-actions">
        {latest ? (
          <button type="button" className="btn btn--secondary btn--sm" onClick={() => setDate(latest.date)}>
            Letzten Tag mit Daten ansehen ({fmtDayLabel(latest.date, today)})
          </button>
        ) : null}
        {date !== today ? (
          <button type="button" className="btn btn--ghost btn--sm" onClick={() => setDate(today)}>Zu heute</button>
        ) : null}
      </div>
    </Card>
  )
}

/** Datenhinweis-Chips (data_flags) – nur die für die Seite relevanten. */
export function FlagChips({ flags, only }: { flags: readonly DataFlag[]; only: readonly DataFlag[] }) {
  const shown = flags.filter((f) => only.includes(f))
  if (!shown.length) return null
  return (
    <div className="chip-row dd-flags">
      {shown.map((f) => (
        <Chip key={f} tone="neutral" icon={<Icon name="info" size={14} />}>{DATA_FLAG_TEXT[f]}</Chip>
      ))}
    </div>
  )
}

/** Legende der Herzfrequenzzonen mit bpm-Bereichen. */
export function HrZoneLegend({ info }: { info: HrZoneInfo }) {
  const r = (n: number) => Math.round(n)
  const range = (z: number): string => {
    if (z === 0) return `< ${r(info.bounds[0])}`
    if (z === 5) return `≥ ${r(info.bounds[4])}`
    return `${r(info.bounds[z - 1])}–${r(info.bounds[z])}`
  }
  return (
    <ul className="dd-zones" aria-label="Herzfrequenzzonen, Grenzen in Schlägen pro Minute">
      {HR_ZONE_COLORS.map((c, z) => (
        <li key={z}>
          <span className="dd-zones__swatch" style={{ background: c }} />
          <span className="dd-zones__name">{HR_ZONE_LABELS[z]}</span>
          <span className="dd-zones__range num">{range(z)}</span>
        </li>
      ))}
    </ul>
  )
}

/** "7:12" (Stunden:Minuten ohne Einheit). */
export const hm = (min: number | null | undefined): string => fmtDuration(min).replace(' h', '')
/** "+17 min" / "−22 min" / "0 min". */
export function signedMin(min: number): string {
  const v = Math.round(min)
  return v > 0 ? `+${v} min` : v < 0 ? `−${Math.abs(v)} min` : '0 min'
}
