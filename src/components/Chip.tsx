import type { CSSProperties, ReactNode } from 'react'
import { Link } from 'react-router-dom'

export type ChipTone = 'neutral' | 'ok' | 'warn' | 'alert' | 'info' | 'sleep' | 'strain'

export interface ChipProps {
  tone?: ChipTone
  /** Eigene Akzentfarbe (CSS-Farbe oder Variable), überschreibt `tone`. */
  color?: string
  icon?: ReactNode
  /** Als Link (Router-Pfad). */
  to?: string
  /** Als Button. */
  onClick?: () => void
  /** Hervorgehoben (Auswahl). */
  selected?: boolean
  children: ReactNode
  title?: string
}

/** Kleine Pille für Status, Marker und Filter. Klickbar über `to`/`onClick` (Touchfläche ≥ 44 px). */
export function Chip({ tone = 'neutral', color, icon, to, onClick, selected, children, title }: ChipProps) {
  const cls = `chip chip--${tone}${selected ? ' is-selected' : ''}${to || onClick ? ' chip--interactive' : ''}`
  const style = color ? ({ ['--chip-color' as string]: color } as CSSProperties) : undefined
  const inner = (
    <>
      {icon ? <span className="chip__icon">{icon}</span> : null}
      <span className="chip__text">{children}</span>
    </>
  )
  if (to) return <Link to={to} className={cls} style={style} title={title}>{inner}</Link>
  if (onClick) return <button type="button" className={cls} style={style} onClick={onClick} aria-pressed={selected} title={title}>{inner}</button>
  return <span className={cls} style={style} title={title}>{inner}</span>
}
