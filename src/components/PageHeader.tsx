import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { Icon } from './Icon.tsx'

export interface PageHeaderProps {
  title: string
  subtitle?: ReactNode
  /** true = Zurück-Pfeil (Browser-Verlauf), String = Router-Pfad als Ziel. */
  back?: boolean | string
  /** Element rechts (Knopf, Chip). */
  right?: ReactNode
}

/** Seitenkopf für Unterseiten: optionaler Zurück-Pfeil, Titel, Untertitel, rechts Platz für Aktionen. */
export function PageHeader({ title, subtitle, back, right }: PageHeaderProps) {
  const nav = useNavigate()
  return (
    <header className="page-head">
      {back ? (
        <button
          type="button"
          className="iconbtn"
          aria-label="Zurück"
          onClick={() => (typeof back === 'string' ? nav(back) : nav(-1))}
        >
          <Icon name="arrow-left" />
        </button>
      ) : null}
      <div className="page-head__text">
        <h1 className="page-head__title">{title}</h1>
        {subtitle ? <div className="page-head__sub">{subtitle}</div> : null}
      </div>
      {right}
    </header>
  )
}
