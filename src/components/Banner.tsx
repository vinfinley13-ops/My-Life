import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Icon } from './Icon.tsx'

export type BannerTone = 'info' | 'warn' | 'alert' | 'demo'

export interface BannerAction {
  label: string
  /** Router-Pfad … */
  to?: string
  /** … oder Handler. */
  onClick?: () => void
}
export interface BannerProps {
  tone?: BannerTone
  title?: string
  children?: ReactNode
  action?: BannerAction
  onDismiss?: () => void
}

/** Hinweisleiste (Status-Meldungen, Demo-Hinweis). `alert` = rot, `warn` = gelb, `info` = grau, `demo` = blau. */
export function Banner({ tone = 'info', title, children, action, onDismiss }: BannerProps) {
  const act = action ? (
    action.to ? (
      <Link to={action.to} className="banner__action">{action.label}</Link>
    ) : (
      <button type="button" className="banner__action" onClick={action.onClick}>{action.label}</button>
    )
  ) : null
  return (
    <div className={`banner banner--${tone}`} role={tone === 'alert' ? 'alert' : 'status'}>
      <Icon name={tone === 'info' || tone === 'demo' ? 'info' : 'alert'} className="banner__icon" />
      <div className="banner__body">
        {title ? <strong className="banner__title">{title}</strong> : null}
        {children ? <span className="banner__text">{children}</span> : null}
      </div>
      {act}
      {onDismiss ? (
        <button type="button" className="iconbtn banner__close" onClick={onDismiss} aria-label="Hinweis schließen">
          <Icon name="close" />
        </button>
      ) : null}
    </div>
  )
}
