import { useState } from 'react'
import type { EventRow, EventType, ISODate } from '../../types/db.ts'
import { EVENT_TYPE_COLOR, EVENT_TYPE_LABEL, EVENT_TYPES, eventEnd, eventRangeText } from '../../lib/eventTypes.ts'
import { eventIconNodes, EventTypeIcon } from '../Icon.tsx'
import type { Geo } from './types.ts'

export interface EventMarkersProps {
  events: EventRow[]
  /** Geometrie des Diagramms (Tagesachse). Wird vom ChartFrame automatisch übergeben. */
  geo: Geo
  /** Sichtbarer Zeitraum [von, bis]. */
  domain: [ISODate, ISODate]
  /**
   * 'back' = Linien/Bänder (hinter den Datenmarken), 'front' = Symbole + Label-Blase (obenauf), 'all' = beides.
   * Der ChartFrame nutzt 'back' und 'front' getrennt.
   */
  layer?: 'all' | 'back' | 'front'
  /** Gesteuerte Auswahl (ChartFrame). Ohne diese Props verwaltet die Komponente die Auswahl selbst. */
  selectedId?: string | null
  onSelect?: (id: string | null) => void
  /** Ohne Symbole und Label (z. B. Sparkline). */
  minimal?: boolean
}

interface Placed {
  e: EventRow
  color: string
  multi: boolean
  x0: number
  x1: number
  cx: number
}

/**
 * Overlay für alle zeitbasierten Diagramme: eintägige Ereignisse als gestrichelte Linie mit Typ-Symbol oben,
 * mehrtägige als halbtransparentes Band. Tippen/Klicken auf das Symbol zeigt das Label.
 * Farben: --event-exam, --event-competition, --event-travel, --event-illness, --event-other.
 */
export function EventMarkers({ events, geo, domain, layer = 'all', selectedId, onSelect, minimal }: EventMarkersProps) {
  const [own, setOwn] = useState<string | null>(null)
  const sel = selectedId !== undefined ? selectedId : own
  const select = onSelect ?? setOwn
  const [d0, d1] = domain
  const placed: Placed[] = []
  for (const e of events) {
    const s = e.start_date < d0 ? d0 : e.start_date
    const en = eventEnd(e)
    const t = en > d1 ? d1 : en
    if (s > t) continue
    const multi = !!e.end_date && e.end_date !== e.start_date
    const half = geo.binW / 2
    const x0 = geo.x(s) - half
    const x1 = geo.x(t) + half
    placed.push({ e, color: EVENT_TYPE_COLOR[e.type], multi, x0, x1, cx: multi ? (x0 + x1) / 2 : geo.x(s) })
  }
  if (!placed.length) return null
  const showBack = layer === 'all' || layer === 'back'
  const showFront = (layer === 'all' || layer === 'front') && !minimal
  const iconY = geo.top - 14
  const selected = placed.find((p) => p.e.id === sel)

  return (
    <g className="event-markers">
      {showBack
        ? placed.map((p) =>
            p.multi ? (
              <g key={p.e.id} pointerEvents="none">
                <rect x={p.x0} y={geo.top} width={Math.max(2, p.x1 - p.x0)} height={geo.plotH} fill={p.color} opacity={0.13} />
                <rect x={p.x0} y={geo.top} width={Math.max(2, p.x1 - p.x0)} height={2} fill={p.color} opacity={0.7} />
              </g>
            ) : (
              <line
                key={p.e.id} x1={p.cx} x2={p.cx} y1={geo.top} y2={geo.bottom}
                stroke={p.color} strokeWidth={1.25} strokeDasharray="3 3" opacity={0.85} pointerEvents="none"
              />
            ),
          )
        : null}
      {showFront
        ? placed.map((p) => (
            <g
              key={p.e.id} className="event-markers__icon" role="button" tabIndex={0} aria-label={`${EVENT_TYPE_LABEL[p.e.type]}: ${p.e.label}`}
              onClick={() => select(sel === p.e.id ? null : p.e.id)}
              onKeyDown={(ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); select(sel === p.e.id ? null : p.e.id) } }}
              style={{ cursor: 'pointer', outline: 'none' }}
            >
              <rect x={p.cx - 22} y={iconY - 16} width={44} height={34} fill="transparent" />
              <circle cx={p.cx} cy={iconY} r={10} fill="var(--surface-2)" stroke={p.color} strokeWidth={1.5} />
              <g
                transform={`translate(${p.cx - 6},${iconY - 6}) scale(0.5)`} stroke={p.color} fill="none"
                strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round" pointerEvents="none"
              >
                {eventIconNodes(p.e.type)}
              </g>
            </g>
          ))
        : null}
      {showFront && selected ? <EventLabel p={selected} geo={geo} onClose={() => select(null)} /> : null}
    </g>
  )
}

function EventLabel({ p, geo, onClose }: { p: Placed; geo: Geo; onClose: () => void }) {
  const line2 = `${EVENT_TYPE_LABEL[p.e.type]} · ${eventRangeText(p.e)}`
  const w = Math.min(geo.width - 8, Math.max(p.e.label.length * 7.4, line2.length * 6.2) + 22)
  const x = Math.min(Math.max(4, p.cx - w / 2), geo.width - w - 4)
  const y = geo.top + 6
  return (
    <g onClick={onClose} style={{ cursor: 'pointer' }} className="event-markers__label">
      <rect x={x} y={y} width={w} height={42} rx={9} fill="var(--surface-2)" stroke={p.color} strokeWidth={1} />
      <text x={x + 11} y={y + 17} className="chart__tt-title" style={{ fill: 'var(--text)', fontWeight: 700, fontSize: 12.5 }}>{p.e.label}</text>
      <text x={x + 11} y={y + 33} className="chart__tick" style={{ fill: 'var(--text-2)', fontSize: 11 }}>{line2}</text>
    </g>
  )
}

/** Legende der Ereignistypen (Symbol + Name), z. B. unter den Trend-Diagrammen. */
export function EventLegend({ types = EVENT_TYPES }: { types?: readonly EventType[] }) {
  return (
    <ul className="event-legend" aria-label="Legende der Ereignistypen">
      {types.map((t) => (
        <li key={t} className="event-legend__item" style={{ color: EVENT_TYPE_COLOR[t] }}>
          <EventTypeIcon type={t} size={16} />
          <span>{EVENT_TYPE_LABEL[t]}</span>
        </li>
      ))}
    </ul>
  )
}
