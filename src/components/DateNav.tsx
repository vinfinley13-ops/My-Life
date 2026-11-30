import type { ISODate } from '../types/db.ts'
import { addDays, todayISO } from '../lib/dates.ts'
import { fmtDateLong, fmtDayLabel } from '../lib/format.ts'
import { Icon } from './Icon.tsx'

export interface DateNavProps {
  date: ISODate
  onChange: (date: ISODate) => void
  /** Spätestes wählbares Datum (Standard: heute). */
  max?: ISODate
  /** Frühestes wählbares Datum. */
  min?: ISODate
}

/** Datumskopf mit Pfeilen: "Heute" / "Gestern" / "Mo., 24.11." plus ausgeschriebenes Datum. */
export function DateNav({ date, onChange, max, min }: DateNavProps) {
  const today = todayISO()
  const hi = max ?? today
  return (
    <div className="datenav">
      <button type="button" className="iconbtn" aria-label="Vorheriger Tag" disabled={!!min && date <= min} onClick={() => onChange(addDays(date, -1))}>
        <Icon name="chevron-left" />
      </button>
      <div className="datenav__text">
        <div className="datenav__title">{fmtDayLabel(date, today)}</div>
        <div className="datenav__sub">{fmtDateLong(date)}</div>
      </div>
      <button type="button" className="iconbtn" aria-label="Nächster Tag" disabled={date >= hi} onClick={() => onChange(addDays(date, 1))}>
        <Icon name="chevron-right" />
      </button>
    </div>
  )
}
