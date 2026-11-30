import type { ReactNode } from 'react'
import type { AsyncState } from '../lib/hooks.ts'
import { Icon, type IconName } from './Icon.tsx'
import { Card } from './Card.tsx'

export interface EmptyStateProps {
  title: string
  /** Erklärender Text. */
  children?: ReactNode
  icon?: IconName
  action?: ReactNode
}

/** Leerzustand in einer Karte. */
export function EmptyState({ title, children, icon = 'info', action }: EmptyStateProps) {
  return (
    <div className="card empty">
      <div className="empty__icon"><Icon name={icon} /></div>
      <h2 className="lg empty__title">{title}</h2>
      {children ? <p className="muted empty__text">{children}</p> : null}
      {action ? <div className="empty__action">{action}</div> : null}
    </div>
  )
}

/** Standard-Leerzustand "Noch keine Daten" (SPEC 6.5). */
export function NoDataState() {
  return (
    <EmptyState title="Noch keine Daten" icon="activities">
      Der erste Sync läuft automatisch – oder in GitHub Actions „Sync“ manuell starten.
    </EmptyState>
  )
}

/** Fehlerkarte "Daten konnten nicht geladen werden" mit "Erneut versuchen" (SPEC 6.5). */
export function ErrorCard({ error, onRetry }: { error: { message: string; kind?: string; maybePaused?: boolean }; onRetry?: () => void }) {
  return (
    <div className="card empty empty--error" role="alert">
      <div className="empty__icon empty__icon--alert"><Icon name="alert" /></div>
      <h2 className="lg empty__title">Daten konnten nicht geladen werden</h2>
      <p className="muted empty__text">{error.message}</p>
      {error.maybePaused ? (
        <p className="muted empty__text">Supabase-Projekt evtl. pausiert – im Dashboard fortsetzen.</p>
      ) : null}
      {onRetry ? (
        <div className="empty__action">
          <button type="button" className="btn btn--secondary" onClick={onRetry}>
            <Icon name="refresh" size={18} /> Erneut versuchen
          </button>
        </div>
      ) : null}
    </div>
  )
}

/** Platzhalter-Karte während des Ladens. */
export function SkeletonCard({ height = 160 }: { height?: number }) {
  return <div className="skeleton" style={{ height, borderRadius: 'var(--radius)' }} aria-hidden="true" />
}

export interface LoadableProps<T> {
  q: AsyncState<T>
  children: (data: T) => ReactNode
  /** Eigener Platzhalter, Standard: eine graue Karte. */
  skeleton?: ReactNode
}

/**
 * Zeigt je nach Zustand von useAsync: Platzhalter, Fehlerkarte (mit "Erneut versuchen") oder den Inhalt.
 *   <Loadable q={q}>{(rows) => <Liste rows={rows} />}</Loadable>
 */
export function Loadable<T>({ q, children, skeleton }: LoadableProps<T>) {
  if (q.error && q.data === undefined) return <ErrorCard error={q.error} onRetry={q.reload} />
  if (q.data === undefined) return <>{skeleton ?? <SkeletonCard />}</>
  return (
    <>
      {q.error ? <ErrorCard error={q.error} onRetry={q.reload} /> : null}
      {children(q.data)}
    </>
  )
}

/** Hinweis-Karte "Keine Daten für diesen Tag". */
export function NoDayData({ children }: { children?: ReactNode }) {
  return (
    <Card>
      <p className="muted">{children ?? 'Für diesen Tag liegen keine Daten vor.'}</p>
    </Card>
  )
}
