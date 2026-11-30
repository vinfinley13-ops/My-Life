import type { EventRow, ISODate } from '../../types/db.ts'
import { fmtDateShort } from '../../lib/format.ts'
import { ChartFrame } from './ChartFrame.tsx'
import type { Anchor, ChartPoint, Geo, XVal } from './types.ts'
import { autoDomain, defaultFmtY, linePath, runs } from './util.ts'

export interface SparklineProps {
  /** Werte (Index = x) oder Punkte {x, y}. null = Lücke. */
  data: Array<number | null> | ChartPoint[]
  /** Kalendertage zu `data` (gleiche Länge), damit Tooltip das Datum zeigt und Ereignisse passen. */
  dates?: ISODate[]
  height?: number
  color?: string
  /** Normalbereich als Band hinterlegen (Health-Monitor). */
  band?: { low: number | null; high: number | null } | null
  /** Letzten Wert mit Punkt markieren (Standard ja). */
  showLast?: boolean
  /** Ereignisse als dünne Linien/Bänder (nur mit `dates`). */
  events?: EventRow[]
  /** Fester Wertebereich, sonst aus den Daten (inkl. Band). */
  yDomain?: [number, number]
  formatY?: (v: number) => string
  /** Einheit im Tooltip, z. B. " ms". */
  unit?: string
  ariaLabel?: string
}

/** Kleine Linie ohne Achsen (Tippen/Hovern zeigt den Wert). */
export function Sparkline({ data, dates, height = 40, color = 'var(--strain)', band, showLast = true, events, yDomain, formatY, unit = '', ariaLabel }: SparklineProps) {
  const pts: ChartPoint[] =
    data.length && typeof data[0] === 'object' && data[0] !== null
      ? (data as ChartPoint[])
      : (data as Array<number | null>).map((y, i) => ({ x: dates ? dates[i] : i, y }))
  const n = pts.length
  const xDomain: [XVal, XVal] = dates && dates.length ? [dates[0], dates[dates.length - 1]] : [0, Math.max(1, n - 1)]
  const yd = yDomain ?? autoDomain([...pts.map((p) => p.y), band?.low, band?.high], { pad: 0.18 })
  const fmt = formatY ?? defaultFmtY
  const anchors = (geo: Geo): Anchor[] =>
    pts.filter((p) => p.y !== null).map((p) => ({
      x: geo.x(p.x), y: geo.y(p.y as number),
      title: typeof p.x === 'string' ? fmtDateShort(p.x) : `Tag ${(p.x as number) + 1}`,
      rows: [{ value: `${fmt(p.y as number)}${unit}`, color }],
    }))
  const lastIdx = (() => { for (let i = pts.length - 1; i >= 0; i--) if (pts[i].y !== null) return i; return -1 })()
  return (
    <ChartFrame height={height} xDomain={xDomain} yDomain={yd} minimal events={dates ? events : undefined} anchors={anchors} ariaLabel={ariaLabel} className="chart--spark" padding={{ left: 3, right: 5, top: 5, bottom: 5 }}>
      {(geo) => {
        const rs = runs(pts.map((p) => ({ x: geo.x(p.x), y: p.y === null ? null : geo.y(p.y) })))
        return (
          <>
            {band && band.low !== null && band.high !== null ? (
              <rect x={geo.left} width={geo.plotW} y={geo.y(Math.min(yd[1], band.high))} height={Math.max(0, geo.y(Math.max(yd[0], band.low)) - geo.y(Math.min(yd[1], band.high)))} fill="var(--text-2)" opacity={0.16} rx={3} />
            ) : null}
            {rs.map((r, i) => (r.length > 1 ? <path key={i} d={linePath(r)} fill="none" stroke={color} strokeWidth={1.75} strokeLinejoin="round" strokeLinecap="round" /> : null))}
            {showLast && lastIdx >= 0 ? <circle cx={geo.x(pts[lastIdx].x)} cy={geo.y(pts[lastIdx].y as number)} r={3.2} fill={color} stroke="var(--surface)" strokeWidth={1.5} /> : null}
          </>
        )
      }}
    </ChartFrame>
  )
}
