import type { ISODate } from '../../types/db.ts'
import { fmtDateShort } from '../../lib/format.ts'
import { ChartFrame } from './ChartFrame.tsx'
import type { Anchor, ChartBase, ChartPoint, Geo, TooltipRow, XVal } from './types.ts'
import { autoDomain, defaultFmtY, domainFromData, fmtHourMinute, isDateVal, linePath, runs } from './util.ts'

export interface BarChartProps extends ChartBase {
  /** Balken; `y: null` = kein Balken (Lücke). `color` je Balken überschreibt `color`. */
  data: ChartPoint[]
  /** Balkenfarbe (Standard `--strain`). */
  color?: string
  /** Kategoriale x-Achse (z. B. Wochentage): x-Werte in `data` sind Indizes 0…n−1. xDomain entfällt dann. */
  categories?: string[]
  /** Überlagerte Linie, z. B. Schlafbedarf. */
  line?: ChartPoint[]
  lineColor?: string
  lineLabel?: string
  /** Zielkorridor als Fläche hinter den Balken, z. B. Strain-Ziel je Tag. */
  corridor?: { x: XVal; low: number; high: number }[]
  corridorColor?: string
  corridorLabel?: string
  /** Name der Balken im Tooltip, z. B. "Strain". */
  label?: string
  /** Einheit im Tooltip, z. B. " h" oder " Schritte". */
  unit?: string
}

/**
 * Balkendiagramm mit optionaler Linie (Bedarf) und Korridorfläche (Ziel). Tagesachse oder Kategorien.
 *   <BarChart data={strainPts} xDomain={[from, to]} yDomain={[0, 21]} corridor={targets} events={events} />
 */
export function BarChart(props: BarChartProps) {
  const { data, color = 'var(--strain)', categories, line, lineColor = 'var(--text)', lineLabel, corridor, corridorColor = 'var(--strain)', corridorLabel = 'Ziel', label, unit = '' } = props
  const xDomain: [XVal, XVal] = categories ? [0, Math.max(0, categories.length - 1)] : (props.xDomain ?? domainFromData(data, line ?? []))
  const yDomain =
    props.yDomain ?? autoDomain([...data.map((p) => p.y), ...(line ?? []).map((p) => p.y), ...(corridor ?? []).map((c) => c.high)], { zero: true })
  const fmtY = props.formatY ?? defaultFmtY
  const titleOf = (x: XVal): string =>
    categories ? (categories[x as number] ?? '') : props.formatX ? props.formatX(x) : isDateVal(x) ? fmtDateShort(x as ISODate) : fmtHourMinute(x as number)

  const anchors = (geo: Geo): Anchor[] => {
    const map = new Map<string, { x: XVal; rows: TooltipRow[] }>()
    const get = (x: XVal) => {
      const k = String(x)
      let e = map.get(k)
      if (!e) {
        e = { x, rows: [] }
        map.set(k, e)
      }
      return e
    }
    data.forEach((p) => { if (p.y !== null) get(p.x).rows.push({ label: label, value: `${fmtY(p.y)}${unit}`, color: p.color ?? color }) })
    ;(line ?? []).forEach((p) => { if (p.y !== null) get(p.x).rows.push({ label: lineLabel, value: `${fmtY(p.y)}${unit}`, color: lineColor }) })
    ;(corridor ?? []).forEach((c) => get(c.x).rows.push({ label: corridorLabel, value: `${fmtY(c.low)}–${fmtY(c.high)}`, color: corridorColor }))
    return [...map.values()].map((e) => ({ x: geo.x(e.x), title: titleOf(e.x), rows: e.rows })).sort((a, b) => a.x - b.x)
  }

  return (
    <ChartFrame
      height={props.height ?? 180} xDomain={xDomain} yDomain={yDomain} categories={categories} bands={props.bands} events={props.events}
      yTicks={props.yTicks} xTicks={props.xTicks} formatX={props.formatX} formatY={props.formatY} ariaLabel={props.ariaLabel}
      anchors={anchors}
    >
      {(geo) => {
        const barW = Math.max(1.5, Math.min(geo.binW * 0.66, 30))
        const base = geo.y(Math.max(0, yDomain[0]))
        return (
          <>
            {corridor?.map((c, i) => {
              const yTop = geo.y(Math.min(yDomain[1], c.high))
              const yBot = geo.y(Math.max(yDomain[0], c.low))
              return <rect key={`c${i}`} x={geo.x(c.x) - geo.binW / 2} y={yTop} width={geo.binW + 0.5} height={Math.max(0, yBot - yTop)} fill={corridorColor} opacity={0.26} />
            })}
            {data.map((p, i) => {
              if (p.y === null) return null
              const yy = geo.y(Math.min(Math.max(p.y, yDomain[0]), yDomain[1]))
              const top = Math.min(yy, base)
              const h = Math.max(1.5, Math.abs(base - yy))
              return <rect key={`b${i}`} x={geo.x(p.x) - barW / 2} y={top} width={barW} height={h} rx={Math.min(3, barW / 2)} fill={p.color ?? color} />
            })}
            {line
              ? runs(line.map((p) => ({ x: geo.x(p.x), y: p.y === null ? null : geo.y(p.y) }))).map((r, i) =>
                  r.length > 1 ? (
                    <path key={`l${i}`} d={linePath(r)} fill="none" stroke={lineColor} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" strokeDasharray="5 4" />
                  ) : (
                    <circle key={`l${i}`} cx={r[0].x} cy={r[0].y} r={3} fill={lineColor} />
                  ),
                )
              : null}
          </>
        )
      }}
    </ChartFrame>
  )
}
