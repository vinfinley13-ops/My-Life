import { useState } from 'react'
import type { EventRow, ISODate } from '../../types/db.ts'
import { EVENT_TYPE_COLOR, EVENT_TYPE_LABEL, eventEnd } from '../../lib/eventTypes.ts'
import { addDays, diffDays, endOfWeek, parseISODate, startOfWeek, todayISO } from '../../lib/dates.ts'
import { fmtDateShort, fmtMonthShort } from '../../lib/format.ts'
import { useElementWidth } from '../../lib/hooks.ts'

export interface HeatCell {
  date: ISODate
  value: number | null
}
export interface HeatmapProps {
  /** Ein Eintrag je Tag; fehlende Tage zeigen die Leerfarbe. */
  data: HeatCell[]
  /** Erster und letzter Tag des Gitters (einschließlich). */
  from: ISODate
  to: ISODate
  /** Wert → Farbe, z. B. recoveryHeatColor, strainHeatColor, sleepHeatColor aus lib/zones.ts. */
  colorOf: (value: number | null) => string
  /** Wert → Text im Tooltip, z. B. (v) => `${v} %`. */
  formatValue?: (value: number) => string
  /** Größte Zellengröße in px (Standard 28). */
  maxCell?: number
  /** Legende unter dem Gitter: [{label, color}]. */
  legend?: { label: string; color: string }[]
  ariaLabel?: string
  /** Ereignisse: Tage mit Ereignis bekommen einen kleinen Punkt in der Typfarbe, der Tooltip nennt das Ereignis. */
  events?: EventRow[]
}

const ROW_LABELS: Record<number, string> = { 0: 'Mo', 2: 'Mi', 4: 'Fr' }

/**
 * Kalender-Heatmap: 7 Zeilen (Mo–So) × Wochen, Monatsnamen oben, Tippen zeigt Datum und Wert.
 * Passt die Zellengröße der Breite an (12 Monate passen auf ein Handy).
 */
export function Heatmap({ data, from, to, colorOf, formatValue = (v) => String(v), maxCell = 28, legend, ariaLabel, events }: HeatmapProps) {
  const [ref, width] = useElementWidth<HTMLDivElement>()
  const [sel, setSel] = useState<ISODate | null>(null)
  const map = new Map(data.map((d) => [d.date, d.value]))
  const evByDate = new Map<ISODate, EventRow>()
  for (const e of events ?? []) {
    const end = eventEnd(e) > to ? to : eventEnd(e)
    let d = e.start_date < from ? from : e.start_date
    for (let i = 0; d <= end && i < 400; i++, d = addDays(d, 1)) if (!evByDate.has(d)) evByDate.set(d, e)
  }
  const gridStart = startOfWeek(from)
  const cols = Math.round(diffDays(gridStart, endOfWeek(to)) / 7) + 1
  const labelW = 22
  const topH = 16
  const gap = width > 0 && (width - labelW) / cols < 12 ? 1.5 : 3
  const cell = Math.max(3, Math.min(maxCell, (width - labelW - gap * (cols - 1)) / cols))
  const height = Math.ceil(topH + 7 * cell + 6 * gap) + 2
  const today = todayISO()
  // Monatsnamen über der ersten Spalte des Monats; Namen, die sich überlappen würden, entfallen
  // (bei 12 Monaten auf dem Handy erscheint dann nur jeder zweite Monat).
  const months: { col: number; label: string }[] = []
  const minGapPx = 30
  for (let c = 0; c < cols; c++) {
    const d = addDays(gridStart, c * 7)
    const first = d < from ? from : d
    const prev = c === 0 ? null : addDays(gridStart, (c - 1) * 7)
    if (c === 0 || parseISODate(d).m !== parseISODate(prev as ISODate).m) {
      if (first > to) continue
      const last = months[months.length - 1]
      if (last && (c - last.col) * (cell + gap) < minGapPx) {
        if (last.col === 0) months[months.length - 1] = { col: c, label: fmtMonthShort(d) } // angeschnittener erster Monat weicht
        continue
      }
      months.push({ col: c, label: fmtMonthShort(d) })
    }
  }
  const selVal = sel ? map.get(sel) ?? null : null
  return (
    <div className="heatmap" ref={ref}>
      {width > 0 ? (
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={ariaLabel}>
          {months.map((m, i) => (
            <text key={i} x={labelW + m.col * (cell + gap)} y={10} className="chart__tick">{m.label}</text>
          ))}
          {Object.entries(ROW_LABELS).map(([r, t]) => (
            <text key={r} x={0} y={topH + Number(r) * (cell + gap) + cell / 2 + 4} className="chart__tick" style={{ fontSize: 10 }}>{t}</text>
          ))}
          {Array.from({ length: cols * 7 }, (_, i) => {
            const c = Math.floor(i / 7)
            const r = i % 7
            const d = addDays(gridStart, c * 7 + r)
            if (d < from || d > to) return null
            const v = map.get(d) ?? null
            const x = labelW + c * (cell + gap)
            const y = topH + r * (cell + gap)
            const ev = evByDate.get(d)
            const dotR = Math.max(1.8, Math.min(3.2, cell / 5))
            return (
              <g key={d}>
                <rect
                  x={x} y={y} width={cell} height={cell} rx={Math.min(4, cell / 4)} fill={colorOf(v)}
                  stroke={d === sel ? 'var(--text)' : d === today ? 'var(--text-2)' : 'none'} strokeWidth={d === sel ? 2 : 1.25}
                  style={{ cursor: 'pointer' }} onPointerDown={() => setSel(d === sel ? null : d)}
                  onPointerEnter={(e) => { if (e.pointerType === 'mouse') setSel(d) }}
                >
                  <title>{`${fmtDateShort(d)}: ${v === null ? '–' : formatValue(v)}${ev ? ` · ${EVENT_TYPE_LABEL[ev.type]}: ${ev.label}` : ''}`}</title>
                </rect>
                {ev && cell >= 6 ? (
                  <circle cx={x + cell - dotR - 1} cy={y + dotR + 1} r={dotR} fill={EVENT_TYPE_COLOR[ev.type]} stroke="var(--bg)" strokeWidth={0.75} pointerEvents="none" data-event={ev.id} />
                ) : null}
              </g>
            )
          })}
        </svg>
      ) : null}
      <div className="heatmap__tip" aria-live="polite">
        {sel ? <span><strong>{fmtDateShort(sel)}</strong> · {selVal === null ? 'keine Daten' : formatValue(selVal)}{evByDate.get(sel) ? <> · <span style={{ color: EVENT_TYPE_COLOR[(evByDate.get(sel) as EventRow).type] }}>{EVENT_TYPE_LABEL[(evByDate.get(sel) as EventRow).type]}: {(evByDate.get(sel) as EventRow).label}</span></> : null}</span> : <span className="faint">Tag antippen für Details</span>}
      </div>
      {legend ? (
        <ul className="heatmap__legend">
          {legend.map((l) => (
            <li key={l.label}><span className="dot" style={{ background: l.color }} />{l.label}</li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}
