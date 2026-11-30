import { useId } from 'react'
import { DASH, fmtNum } from '../../lib/format.ts'

export interface HalfGaugeProps {
  /** Wert 0…max; null → leere Skala mit "–". */
  value: number | null
  max?: number
  /** Farbverlauf entlang der Skala (z. B. STRESS_COLOR_STOPS aus lib/zones.ts). */
  colorStops?: { at: number; color: string }[]
  /** Nachkommastellen der Zahl (Standard 1). */
  digits?: number
  /** Text unter der Zahl, z. B. "Mittel". */
  label?: string
  /** Farbe von Zahl und Marker, sonst aus dem Verlauf. */
  color?: string
  ariaLabel?: string
}

const CX = 100
const CY = 100
const R = 84
const pt = (frac: number): { x: number; y: number } => {
  const a = Math.PI * (1 - frac)
  return { x: CX + R * Math.cos(a), y: CY - R * Math.sin(a) }
}
const arc = (f0: number, f1: number): string => {
  const a = pt(f0)
  const b = pt(f1)
  return `M${a.x.toFixed(2)} ${a.y.toFixed(2)} A${R} ${R} 0 0 1 ${b.x.toFixed(2)} ${b.y.toFixed(2)}`
}

/** Halbkreis-Skala (z. B. Stress 0–3): Track mit Farbverlauf, Füllung bis zum Wert, Marker. */
export function HalfGauge({ value, max = 3, colorStops, digits = 1, label, color, ariaLabel }: HalfGaugeProps) {
  const gid = useId().replace(/:/g, '')
  const has = value !== null && Number.isFinite(value)
  const frac = has ? Math.min(1, Math.max(0, (value as number) / max)) : 0
  const stops = colorStops ?? [{ at: 0, color: 'var(--rec-green)' }, { at: max, color: 'var(--stress)' }]
  const markerColor =
    color ?? (has ? stops.reduce((acc, s) => (s.at <= (value as number) ? s.color : acc), stops[0].color) : 'var(--text-3)')
  const m = pt(frac)
  return (
    <div className="gauge" role="img" aria-label={ariaLabel ?? `Skala: ${has ? fmtNum(value, digits) : DASH} von ${max}`}>
      <svg viewBox="0 0 200 126" className="gauge__svg">
        <defs>
          <linearGradient id={`gg-${gid}`} gradientUnits="userSpaceOnUse" x1={CX - R} x2={CX + R} y1="0" y2="0">
            {stops.map((s, i) => (
              <stop key={i} offset={Math.min(1, Math.max(0, s.at / max))} style={{ stopColor: s.color }} />
            ))}
          </linearGradient>
        </defs>
        <path d={arc(0, 1)} fill="none" stroke="var(--ring-track)" strokeWidth={14} strokeLinecap="round" />
        {has && frac > 0.004 ? <path d={arc(0, frac)} fill="none" stroke={`url(#gg-${gid})`} strokeWidth={14} strokeLinecap="round" /> : null}
        {has ? <circle cx={m.x} cy={m.y} r={9} fill="var(--bg)" stroke={markerColor} strokeWidth={4} /> : null}
        {[0, max].map((t) => {
          const p = pt(t / max)
          return (
            <text key={t} x={p.x} y={CY + 21} textAnchor="middle" className="chart__tick">{t}</text>
          )
        })}
      </svg>
      <div className="gauge__center">
        <div className="gauge__value num" style={{ color: has ? markerColor : 'var(--text-3)' }}>{has ? fmtNum(value, digits) : DASH}</div>
        {label ? <div className="gauge__label">{label}</div> : null}
      </div>
    </div>
  )
}
