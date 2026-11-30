import { useId } from 'react'
import type { ISODate } from '../../types/db.ts'
import { fmtDateShort } from '../../lib/format.ts'
import { ChartFrame } from './ChartFrame.tsx'
import type { Anchor, ChartBase, ChartPoint, Geo, TooltipRow, XVal } from './types.ts'
import { areaPath, autoDomain, defaultFmtY, domainFromData, fmtHourMinute, isDateVal, linePath, runs } from './util.ts'

export interface LineSeries {
  /** Name im Tooltip. */
  label?: string
  data: ChartPoint[]
  color: string
  /** Strichstärke in px (Standard 2). */
  width?: number
  dashed?: boolean
  /** Punkte an jedem Wert zeichnen. */
  dots?: boolean
}

export interface LineChartProps extends ChartBase {
  /** Hauptreihe. Punkte mit `y: null` unterbrechen die Linie. `color` je Punkt färbt dessen Marker. */
  data: ChartPoint[]
  /** Linienfarbe (Standard `--text`). */
  color?: string
  /** Name der Hauptreihe im Tooltip, z. B. "Recovery". */
  label?: string
  /** Einheit im Tooltip, z. B. " %" (mit führendem Leerzeichen). */
  unit?: string
  /** Linie zeichnen (Standard ja). `false` = nur Punkte. */
  line?: boolean
  /** Punkte zeichnen (Standard: ja bei höchstens 45 Punkten). */
  dots?: boolean
  /** Fläche unter der Linie füllen. */
  area?: boolean
  /** Farbverlauf entlang der y-Achse für Linie und Fläche, z. B. STRESS_COLOR_STOPS. */
  colorStops?: { at: number; color: string }[]
  strokeWidth?: number
  /** Weitere Reihen (z. B. gleitender Mittelwert). */
  extra?: LineSeries[]
}

/**
 * Liniendiagramm mit Lücken, Farbbändern, Ereignis-Markern und Tooltip.
 *   <LineChart data={pts} xDomain={[from, to]} yDomain={[0, 100]} bands={RECOVERY_BANDS} events={events} />
 */
export function LineChart(props: LineChartProps) {
  const { data, color = 'var(--text)', label, unit = '', line = true, area, colorStops, strokeWidth = 2, extra = [] } = props
  const gid = useId().replace(/:/g, '')
  const xDomain: [XVal, XVal] = props.xDomain ?? domainFromData(data, ...extra.map((e) => e.data))
  const yDomain = props.yDomain ?? autoDomain([...data, ...extra.flatMap((e) => e.data)].map((p) => p.y))
  const showDots = props.dots ?? data.length <= 45
  const fmtY = props.formatY ?? defaultFmtY
  const titleOf = (x: XVal): string => (props.formatX ? props.formatX(x) : isDateVal(x) ? fmtDateShort(x as ISODate) : fmtHourMinute(x as number))

  const anchors = (geo: Geo): Anchor[] => {
    const map = new Map<string, { x: XVal; rows: TooltipRow[]; y?: number }>()
    const add = (p: ChartPoint, name: string | undefined, col: string, main: boolean) => {
      if (p.y === null) return
      const key = String(p.x)
      let e = map.get(key)
      if (!e) {
        e = { x: p.x, rows: [] }
        map.set(key, e)
      }
      e.rows.push({ label: name, value: `${fmtY(p.y)}${unit}`, color: p.color ?? col })
      if (main || e.y === undefined) e.y = geo.y(p.y)
    }
    data.forEach((p) => add(p, label, color, true))
    extra.forEach((s) => s.data.forEach((p) => add(p, s.label, s.color, false)))
    return [...map.values()].map((e) => ({ x: geo.x(e.x), y: e.y, title: titleOf(e.x), rows: e.rows })).sort((a, b) => a.x - b.x)
  }

  const renderSeries = (geo: Geo, s: { data: ChartPoint[]; color: string; width: number; dashed?: boolean; dots?: boolean; line: boolean; fill?: boolean }) => {
    const pts = s.data.map((p) => ({ x: geo.x(p.x), y: p.y === null ? null : geo.y(p.y), c: p.color }))
    const rs = runs(pts)
    const stroke = colorStops ? `url(#lg-${gid})` : s.color
    return (
      <g>
        {s.fill
          ? rs.filter((r) => r.length > 1).map((r, i) => (
              <path key={`a${i}`} d={areaPath(r, geo.bottom)} fill={colorStops ? `url(#lg-${gid})` : s.color} opacity={colorStops ? 0.28 : 0.16} />
            ))
          : null}
        {s.line
          ? rs.map((r, i) =>
              r.length > 1 ? (
                <path
                  key={`l${i}`} d={linePath(r)} fill="none" stroke={stroke} strokeWidth={s.width}
                  strokeLinejoin="round" strokeLinecap="round" strokeDasharray={s.dashed ? '5 4' : undefined}
                />
              ) : null,
            )
          : null}
        {pts.map((p, i) =>
          p.y !== null && (s.dots || rs.some((r) => r.length === 1 && r[0].x === p.x && r[0].y === p.y)) ? (
            <circle key={`d${i}`} cx={p.x} cy={p.y} r={s.width >= 2.5 ? 3.5 : 3} fill={p.c ?? s.color} stroke="var(--bg)" strokeWidth={1.25} />
          ) : null,
        )}
      </g>
    )
  }

  return (
    <ChartFrame
      height={props.height ?? 180} xDomain={xDomain} yDomain={yDomain} bands={props.bands} events={props.events}
      yTicks={props.yTicks} xTicks={props.xTicks} formatX={props.formatX} formatY={props.formatY} ariaLabel={props.ariaLabel}
      anchors={anchors}
    >
      {(geo) => (
        <>
          {colorStops ? (
            <defs>
              <linearGradient id={`lg-${gid}`} gradientUnits="userSpaceOnUse" x1="0" x2="0" y1={geo.y(yDomain[1])} y2={geo.y(yDomain[0])}>
                {[...colorStops].sort((a, b) => b.at - a.at).map((s, i) => (
                  <stop key={i} offset={Math.min(1, Math.max(0, (yDomain[1] - s.at) / (yDomain[1] - yDomain[0] || 1)))} style={{ stopColor: s.color }} />
                ))}
              </linearGradient>
            </defs>
          ) : null}
          {renderSeries(geo, { data, color, width: strokeWidth, dots: showDots, line, fill: area })}
          {extra.map((s, i) => (
            <g key={i}>{renderSeries(geo, { data: s.data, color: s.color, width: s.width ?? 2, dashed: s.dashed, dots: s.dots ?? false, line: true })}</g>
          ))}
        </>
      )}
    </ChartFrame>
  )
}
