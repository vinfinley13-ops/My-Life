import { useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent, type ReactNode } from 'react'
import type { EventRow, ISODate } from '../../types/db.ts'
import { diffDays } from '../../lib/dates.ts'
import { eventOverlaps } from '../../lib/eventTypes.ts'
import { useElementWidth } from '../../lib/hooks.ts'
import { EventMarkers } from './EventMarkers.tsx'
import type { Anchor, Band, Geo, XKind, XVal } from './types.ts'
import { dateTicks, defaultFmtY, fmtHour, isDateVal, niceTicks } from './util.ts'

export interface ChartFrameProps {
  height: number
  xDomain: [XVal, XVal]
  yDomain: [number, number]
  /** Kategorienamen (nur Balken mit kategorialer x-Achse); x-Werte sind dann Indizes 0…n−1. */
  categories?: string[]
  yTicks?: number[]
  xTicks?: XVal[]
  formatX?: (x: XVal) => string
  formatY?: (y: number) => string
  bands?: Band[]
  events?: EventRow[]
  /** Keine Achsen/Gitter (Sparkline). */
  minimal?: boolean
  ariaLabel?: string
  className?: string
  padding?: Partial<{ left: number; right: number; top: number; bottom: number }>
  /** Datenmarken zeichnen; bekommt die Geometrie in Pixeln. */
  children: (geo: Geo) => ReactNode
  /** Punkte für Tooltip/Hover (Pixelkoordinaten). */
  anchors?: (geo: Geo) => Anchor[]
}

/**
 * Gemeinsamer Rahmen aller Diagramme: misst die Containerbreite, zeichnet Bänder, Gitter, Achsen, Ereignis-Marker
 * und den Tooltip (Tippen/Hovern). Die Diagramm-Komponenten (LineChart, BarChart …) nutzen ihn intern;
 * für eigene Diagramme kann er direkt verwendet werden.
 */
export function ChartFrame(props: ChartFrameProps) {
  const { height, xDomain, yDomain, categories, bands, events, minimal, ariaLabel, className, children, anchors, padding } = props
  const [wrapRef, width] = useElementWidth<HTMLDivElement>()
  const svgRef = useRef<SVGSVGElement>(null)
  const [hover, setHover] = useState<number | null>(null)
  const [selEvent, setSelEvent] = useState<string | null>(null)

  const kind: XKind = categories ? 'category' : isDateVal(xDomain[0]) ? 'date' : 'linear'
  const dateDomain: [ISODate, ISODate] | null = kind === 'date' ? [xDomain[0] as ISODate, xDomain[1] as ISODate] : null
  const visibleEvents = useMemo(
    () => (dateDomain && events ? events.filter((e) => eventOverlaps(e, dateDomain[0], dateDomain[1])) : []),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [events, dateDomain?.[0], dateDomain?.[1]],
  )
  const hasIcons = visibleEvents.length > 0 && !minimal

  const geo: Geo | null = useMemo(() => {
    if (width <= 0) return null
    const left = padding?.left ?? (minimal ? 4 : 36)
    const right = padding?.right ?? (minimal ? 4 : 10)
    const top = padding?.top ?? (hasIcons ? 34 : minimal ? 4 : 10)
    const bottom = height - (padding?.bottom ?? (minimal ? 4 : 24))
    const plotW = Math.max(10, width - left - right)
    const plotH = Math.max(10, bottom - top)
    const [y0, y1] = yDomain
    const y = (v: number) => bottom - ((v - y0) / (y1 - y0 || 1)) * plotH
    let nBins = 0
    let x: (v: XVal) => number
    if (kind === 'date') {
      nBins = diffDays(xDomain[0] as ISODate, xDomain[1] as ISODate) + 1
      const bw = plotW / Math.max(1, nBins)
      x = (v) => left + (diffDays(xDomain[0] as ISODate, v as ISODate) + 0.5) * bw
    } else if (kind === 'category') {
      nBins = categories!.length
      const bw = plotW / Math.max(1, nBins)
      x = (v) => left + ((v as number) + 0.5) * bw
    } else {
      const x0 = xDomain[0] as number
      const x1 = xDomain[1] as number
      x = (v) => left + (((v as number) - x0) / (x1 - x0 || 1)) * plotW
    }
    return { width, height, left, right: width - right, top, bottom, plotW, plotH, kind, nBins, binW: nBins ? plotW / nBins : 0, x, y }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [width, height, xDomain[0], xDomain[1], yDomain[0], yDomain[1], kind, categories, hasIcons, minimal, padding?.left, padding?.right, padding?.top, padding?.bottom])

  // Tippen außerhalb schließt Tooltip und Ereignis-Label (Touch).
  useEffect(() => {
    const onDown = (e: PointerEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setHover(null)
        setSelEvent(null)
      }
    }
    document.addEventListener('pointerdown', onDown)
    return () => document.removeEventListener('pointerdown', onDown)
  }, [wrapRef])

  const anchorList = useMemo(() => (geo && anchors ? anchors(geo) : []), [geo, anchors])

  const pick = (e: RPointerEvent<SVGRectElement>) => {
    if (!svgRef.current || !anchorList.length) return
    const px = e.clientX - svgRef.current.getBoundingClientRect().left
    let best = 0
    let bd = Infinity
    anchorList.forEach((a, i) => {
      const d = Math.abs(a.x - px)
      if (d < bd) {
        bd = d
        best = i
      }
    })
    setHover(best)
    setSelEvent(null)
  }

  // Achsenbeschriftung
  const yTicks = props.yTicks ?? niceTicks(yDomain[0], yDomain[1], 4)
  const fmtY = props.formatY ?? defaultFmtY
  let xTicks: XVal[] = []
  let fmtX: (v: XVal) => string = props.formatX ?? ((v) => String(v))
  if (geo && !minimal) {
    if (props.xTicks) xTicks = props.xTicks
    else if (kind === 'date' && dateDomain) {
      const t = dateTicks(dateDomain[0], dateDomain[1], geo.plotW)
      xTicks = t.ticks
      if (!props.formatX) fmtX = (v) => t.fmt(v as ISODate)
    } else if (kind === 'category') {
      const step = Math.ceil(categories!.length / Math.max(1, Math.floor(geo.plotW / 44)))
      xTicks = categories!.map((_, i) => i).filter((i) => i % step === 0)
      if (!props.formatX) fmtX = (v) => categories![v as number] ?? ''
    } else {
      const lo = xDomain[0] as number
      const hi = xDomain[1] as number
      xTicks = hi - lo >= 24 ? [0, 6, 12, 18, 24].filter((h) => h >= lo && h <= hi) : niceTicks(lo, hi, 4)
      if (!props.formatX) fmtX = (v) => fmtHour(v as number)
    }
  }

  const active = hover !== null ? anchorList[hover] : undefined

  return (
    <div ref={wrapRef} className={`chart${className ? ` ${className}` : ''}`} style={{ height }}>
      {geo ? (
        <svg ref={svgRef} width={geo.width} height={geo.height} viewBox={`0 0 ${geo.width} ${geo.height}`} role="img" aria-label={ariaLabel}>
          {bands?.map((b, i) => {
            const yTop = Math.max(geo.top, geo.y(b.to))
            const yBot = Math.min(geo.bottom, geo.y(b.from))
            return yBot > yTop ? (
              <rect key={i} x={geo.left} y={yTop} width={geo.plotW} height={yBot - yTop} fill={b.color} opacity={b.opacity ?? 0.1} />
            ) : null
          })}
          {!minimal
            ? yTicks.map((t) => (
                <g key={t}>
                  <line x1={geo.left} x2={geo.right} y1={geo.y(t)} y2={geo.y(t)} stroke="var(--border)" strokeWidth={1} opacity={0.7} />
                  <text x={geo.left - 7} y={geo.y(t) + 4} textAnchor="end" className="chart__tick">{fmtY(t)}</text>
                </g>
              ))
            : null}
          {dateDomain && visibleEvents.length ? (
            <EventMarkers events={visibleEvents} geo={geo} domain={dateDomain} layer="back" minimal={minimal} />
          ) : null}
          {children(geo)}
          {!minimal
            ? xTicks.map((t) => {
                const px = geo.x(t)
                const anchor = px < geo.left + 14 ? 'start' : px > geo.right - 14 ? 'end' : 'middle'
                return (
                  <text key={String(t)} x={px} y={geo.bottom + 16} textAnchor={anchor} className="chart__tick">{fmtX(t)}</text>
                )
              })
            : null}
          {dateDomain && visibleEvents.length ? (
            <EventMarkers
              events={visibleEvents} geo={geo} domain={dateDomain} layer="front" minimal={minimal}
              selectedId={selEvent} onSelect={(id) => { setSelEvent(id); setHover(null) }}
            />
          ) : null}
          {anchorList.length ? (
            <rect
              x={geo.left} y={geo.top} width={geo.plotW} height={geo.plotH + 2} fill="transparent"
              style={{ touchAction: 'pan-y', cursor: 'crosshair' }}
              onPointerMove={pick} onPointerDown={pick}
              onPointerLeave={(e) => { if (e.pointerType === 'mouse') setHover(null) }}
            />
          ) : null}
          {active ? <ChartTooltip anchor={active} geo={geo} /> : null}
        </svg>
      ) : null}
    </div>
  )
}

function ChartTooltip({ anchor, geo }: { anchor: Anchor; geo: Geo }) {
  const rowH = 16
  const titleW = anchor.title.length * 6.4
  const rowsW = Math.max(0, ...anchor.rows.map((r) => ((r.label ? r.label.length + 2 : 0) + r.value.length) * 6.6 + (r.color ? 14 : 0)))
  const w = Math.min(geo.width - 8, Math.max(titleW, rowsW) + 22)
  const h = 24 + anchor.rows.length * rowH
  let x = anchor.x + 12
  if (x + w > geo.width - 4) x = anchor.x - 12 - w
  x = Math.max(4, x)
  const y = Math.max(2, geo.top + 2)
  return (
    <g pointerEvents="none" className="chart__tooltip">
      <line x1={anchor.x} x2={anchor.x} y1={geo.top} y2={geo.bottom} stroke="var(--text-2)" strokeWidth={1} opacity={0.55} />
      {anchor.y !== undefined ? (
        <circle cx={anchor.x} cy={anchor.y} r={4.5} fill={anchor.rows[0]?.color ?? 'var(--text)'} stroke="var(--bg)" strokeWidth={2} />
      ) : null}
      <rect x={x} y={y} width={w} height={h} rx={9} fill="var(--surface-2)" stroke="var(--border)" />
      <text x={x + 11} y={y + 16} className="chart__tt-title">{anchor.title}</text>
      {anchor.rows.map((r, i) => {
        const ry = y + 16 + (i + 1) * rowH
        return (
          <g key={i}>
            {r.color ? <circle cx={x + 14} cy={ry - 4} r={3.5} fill={r.color} /> : null}
            <text x={x + (r.color ? 24 : 11)} y={ry} className="chart__tt-row">
              {r.label ? <tspan className="chart__tt-label">{r.label} </tspan> : null}
              <tspan>{r.value}</tspan>
            </text>
          </g>
        )
      })}
    </g>
  )
}

