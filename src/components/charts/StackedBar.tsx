import { useState } from 'react'
import { fmtDurationShort, fmtPct } from '../../lib/format.ts'
import { useElementWidth } from '../../lib/hooks.ts'

export interface StackSegment {
  key: string
  label: string
  /** Größe des Segments (beliebige Einheit, z. B. Minuten). */
  value: number
  color: string
  /** Zusatztext in der Legende, z. B. "50–60 %". */
  hint?: string
}
export interface StackedBarProps {
  data: StackSegment[]
  /** Balkenhöhe in px (Standard 16). */
  height?: number
  /** Legende mit Wert und Anteil unter dem Balken (Standard ja). */
  legend?: boolean
  /** Formatierung des Segmentwerts in Legende/Tooltip (Standard: Minuten als "1:05 h"/"45 min"). */
  formatValue?: (v: number) => string
  /** Bezugsgröße für die Prozentwerte (Standard: Summe aller Segmente). */
  total?: number
  ariaLabel?: string
}

function seg(x: number, y: number, w: number, h: number, rl: number, rr: number): string {
  return `M${x + rl} ${y}H${x + w - rr}${rr ? `A${rr} ${rr} 0 0 1 ${x + w} ${y + rr}` : ''}V${y + h - rr}${rr ? `A${rr} ${rr} 0 0 1 ${x + w - rr} ${y + h}` : ''}H${x + rl}${rl ? `A${rl} ${rl} 0 0 1 ${x} ${y + h - rl}` : ''}V${y + rl}${rl ? `A${rl} ${rl} 0 0 1 ${x + rl} ${y}` : ''}Z`
}

/**
 * Horizontaler gestapelter Balken (Schlafphasen, Zonen) mit Legende. Tippen auf ein Segment hebt es hervor.
 *   <StackedBar data={[{ key:'deep', label:'Tief', value: 84, color:'var(--sleep-deep)' }, …]} />
 */
export function StackedBar({ data, height = 16, legend = true, formatValue = fmtDurationShort, total, ariaLabel }: StackedBarProps) {
  const [ref, width] = useElementWidth<HTMLDivElement>()
  const [active, setActive] = useState<string | null>(null)
  const sum = data.reduce((s, d) => s + Math.max(0, d.value), 0)
  const base = total ?? sum
  const visible = data.filter((d) => d.value > 0)
  const gap = 2
  const usable = Math.max(0, width - gap * Math.max(0, visible.length - 1))
  let x = 0
  const a = data.find((d) => d.key === active)
  return (
    <div className="stacked" ref={ref}>
      {width > 0 && sum > 0 ? (
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={ariaLabel}>
          {visible.map((d, i) => {
            const w = Math.max(2, (d.value / sum) * usable)
            const px = x
            x += w + gap
            const r = Math.min(height / 2, 6)
            return (
              <path
                key={d.key} d={seg(px, 0, w, height, i === 0 ? r : 2, i === visible.length - 1 ? r : 2)} fill={d.color}
                opacity={active && active !== d.key ? 0.4 : 1} style={{ cursor: 'pointer' }}
                onPointerDown={() => setActive(active === d.key ? null : d.key)}
                onPointerEnter={(e) => { if (e.pointerType === 'mouse') setActive(d.key) }}
                onPointerLeave={(e) => { if (e.pointerType === 'mouse') setActive(null) }}
              />
            )
          })}
        </svg>
      ) : (
        <div className="stacked__empty" style={{ height }} />
      )}
      {a ? (
        <div className="stacked__tip">
          <span className="dot" style={{ background: a.color }} /> {a.label} · {formatValue(a.value)} · {fmtPct(base ? (100 * a.value) / base : null)}
        </div>
      ) : null}
      {legend ? (
        <ul className="stacked__legend">
          {data.map((d) => (
            <li key={d.key} className="stacked__row">
              <span className="dot" style={{ background: d.color }} />
              <span className="stacked__name">{d.label}{d.hint ? <span className="xs"> {d.hint}</span> : null}</span>
              <span className="stacked__val num">{formatValue(d.value)}</span>
              <span className="stacked__pct num">{fmtPct(base ? (100 * d.value) / base : null)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}
