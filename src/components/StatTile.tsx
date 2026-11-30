import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { DASH } from '../lib/format.ts'

export interface StatTileProps {
  /** Kleine Beschriftung in Versalien, z. B. "HRV". */
  label: string
  /** Primärzahl (bereits formatiert). null/undefined → "–". */
  value: ReactNode | null | undefined
  /** Einheit neben der Zahl, z. B. "ms". */
  unit?: string
  /** Sekundärtext darunter, z. B. "Ø 14 Tage: 68 ms". */
  sub?: ReactNode
  /** Farbe der Primärzahl (CSS-Farbe/Variable). */
  color?: string
  /** Kachel als Link (Router-Pfad). */
  to?: string
  /** Zusätzlicher Inhalt unten (z. B. <Sparkline />). */
  children?: ReactNode
}

/** Kennzahl-Kachel: Label, große Zahl, Sekundärtext. */
export function StatTile({ label, value, unit, sub, color, to, children }: StatTileProps) {
  const empty = value === null || value === undefined || value === DASH
  const body = (
    <>
      <div className="label tile__label">{label}</div>
      <div className="tile__value num" style={color && !empty ? { color } : undefined}>
        {empty ? DASH : value}
        {unit && !empty ? <span className="unit">{unit}</span> : null}
      </div>
      {sub ? <div className="tile__sub">{sub}</div> : null}
      {children}
    </>
  )
  return to ? <Link to={to} className="tile tile--link">{body}</Link> : <div className="tile">{body}</div>
}
