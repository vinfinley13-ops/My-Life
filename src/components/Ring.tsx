import { useEffect, useState, type ReactNode } from 'react'
import { DASH, fmtNum } from '../lib/format.ts'

export interface RingProps {
  /** Wert 0…max. null → leerer Ring mit "–". */
  value: number | null
  max: number
  /** Farbe des Fortschritts (CSS-Farbe oder Variable). */
  color: string
  /** Beschriftung UNTER dem Ring (Versalien), z. B. "Recovery". */
  label?: string
  /** Kleiner Text unter der Zahl IM Ring, z. B. "von 21". */
  sub?: ReactNode
  /** Eigener Zahlentext statt gerundetem Wert, z. B. "12,4". */
  display?: string
  /** Einheit hinter der Zahl, z. B. "%". */
  unit?: string
  /** Größe in px; Standard: Breite des Containers (max. 100 %). */
  size?: number
  /** Zielkorridor als schmaler Bogen im Ring (in Werteinheiten), z. B. [10.5, 13.5]. */
  target?: [number, number] | null
  /** Strichstärke in viewBox-Einheiten (Standard 9 = --ring-stroke). */
  strokeWidth?: number
  /** Kleine Pille im Ring unter dem Wert, z. B. "vorläufig". */
  badge?: string
  /** Screenreader-Text. */
  ariaLabel?: string
}

const R = 45
const C = 2 * Math.PI * R

/**
 * Ring (SPEC 6.4): Kreis r = 45 in viewBox 100, Track `--ring-track`, Start oben, runde Enden, Wert zentriert.
 * Die Zahl wird mit Container-Einheiten skaliert und passt sich der Ringgröße an.
 */
export function Ring({ value, max, color, label, sub, display, unit, size, target, strokeWidth = 9, badge, ariaLabel }: RingProps) {
  const has = value !== null && Number.isFinite(value)
  const frac = has ? Math.min(1, Math.max(0, (value as number) / max)) : 0
  const [shown, setShown] = useState(0)
  useEffect(() => {
    const id = requestAnimationFrame(() => setShown(frac))
    return () => cancelAnimationFrame(id)
  }, [frac])
  const dash = shown * C
  const text = has ? (display ?? fmtNum(value, 0)) : DASH
  // Der Zielbogen liegt auf einem kleineren Kreis (innen) und braucht dessen eigenen Umfang.
  const RT = R - strokeWidth / 2 - 3.5
  const CT = 2 * Math.PI * RT
  const arc = (a: number, b: number): { dasharray: string; offset: number } => {
    const len = Math.max(0, (b - a) / max) * CT
    return { dasharray: `${len} ${CT - len}`, offset: -(a / max) * CT }
  }
  const tgt = target ? arc(Math.max(0, target[0]), Math.min(max, target[1])) : null
  return (
    <figure className="ringfig" style={size ? { width: size } : undefined}>
      <div className="ring" role="img" aria-label={ariaLabel ?? `${label ?? 'Wert'}: ${text}${unit ?? ''}`}>
        <svg viewBox="0 0 100 100" className="ring__svg">
          <g transform="rotate(-90 50 50)" fill="none">
            <circle cx="50" cy="50" r={R} stroke="var(--ring-track)" strokeWidth={strokeWidth} />
            {has && frac > 0 ? (
              <circle
                cx="50" cy="50" r={R} stroke={color} strokeWidth={strokeWidth} strokeLinecap="round"
                strokeDasharray={`${dash} ${C}`} className="ring__progress"
              />
            ) : null}
            {tgt ? (
              <circle
                cx="50" cy="50" r={RT} stroke="var(--text-2)" strokeWidth={2.2} strokeLinecap="round"
                strokeDasharray={tgt.dasharray} strokeDashoffset={tgt.offset}
                opacity={0.9}
              />
            ) : null}
          </g>
        </svg>
        <div className="ring__center">
          <div className="ring__value num" style={{ color: has ? undefined : 'var(--text-3)' }}>
            {text}
            {has && unit ? <span className="ring__unit">{unit}</span> : null}
          </div>
          {sub ? <div className="ring__sub">{sub}</div> : null}
          {badge ? <div className="ring__badge">{badge}</div> : null}
        </div>
      </div>
      {label ? <figcaption className="label ring__label">{label}</figcaption> : null}
    </figure>
  )
}
