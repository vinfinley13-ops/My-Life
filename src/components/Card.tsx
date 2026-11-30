import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

export interface CardProps {
  /** Kleine Überschrift in Versalien. */
  title?: ReactNode
  /** Element rechts neben der Überschrift (Link, Button, Chip). */
  action?: ReactNode
  children?: ReactNode
  /** Ganze Karte als Link (Router-Pfad, z. B. "/recovery"). */
  to?: string
  /** Ganze Karte als Button. */
  onClick?: () => void
  className?: string
  /** Ohne Innenabstand (z. B. für Listen/Diagramme bis zum Rand). */
  flush?: boolean
  id?: string
}

/** Karte (Oberfläche mit Rand). Optional klickbar über `to` oder `onClick`. */
export function Card({ title, action, children, to, onClick, className = '', flush, id }: CardProps) {
  const cls = `card${flush ? ' card--flush' : ''}${to || onClick ? ' card--link' : ''}${className ? ` ${className}` : ''}`
  const head =
    title || action ? (
      <div className="card__head">
        {title ? <h2 className="label card__title">{title}</h2> : <span />}
        {action}
      </div>
    ) : null
  if (to) {
    return (
      <Link to={to} className={cls} id={id}>
        {head}
        {children}
      </Link>
    )
  }
  if (onClick) {
    return (
      <button type="button" className={cls} onClick={onClick} id={id}>
        {head}
        {children}
      </button>
    )
  }
  return (
    <section className={cls} id={id}>
      {head}
      {children}
    </section>
  )
}
