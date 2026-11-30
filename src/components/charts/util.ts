import type { ISODate } from '../../types/db.ts'
import { addDays, diffDays } from '../../lib/dates.ts'
import { fmtDayMonth, fmtNum, fmtWeekdayShort } from '../../lib/format.ts'
import type { ChartPoint, XVal } from './types.ts'

export const isDateVal = (v: XVal): v is ISODate => typeof v === 'string'

/** "Schöne" Tickwerte zwischen min und max (ca. `count` Stück). */
export function niceTicks(min: number, max: number, count = 4): number[] {
  if (!(max > min)) return [min]
  const raw = (max - min) / count
  const mag = 10 ** Math.floor(Math.log10(raw))
  const norm = raw / mag
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag
  const out: number[] = []
  for (let v = Math.ceil(min / step - 1e-9) * step; v <= max + step * 1e-9; v += step) out.push(Math.round(v * 1e9) / 1e9)
  return out
}

/** Wertebereich aus Zahlen mit Rand; optional 0 einschließen. */
export function autoDomain(values: Array<number | null | undefined>, opts: { zero?: boolean; pad?: number } = {}): [number, number] {
  const v = values.filter((n): n is number => typeof n === 'number' && Number.isFinite(n))
  if (!v.length) return [0, 1]
  let lo = Math.min(...v)
  let hi = Math.max(...v)
  if (opts.zero) lo = Math.min(lo, 0)
  if (hi === lo) {
    hi = lo + 1
    lo = lo - 1 < 0 && opts.zero ? 0 : lo - 1
  }
  const pad = (hi - lo) * (opts.pad ?? 0.12)
  const ticks = niceTicks(opts.zero ? lo : lo - pad, hi + pad, 4)
  const tLo = ticks[0] ?? lo
  const tHi = ticks[ticks.length - 1] ?? hi
  return [opts.zero ? Math.min(0, tLo) : Math.min(lo - pad, tLo), Math.max(hi + pad, tHi)]
}

export interface Pt {
  x: number
  y: number
}
/** Zusammenhängende Läufe ohne Lücken (null unterbricht). */
export function runs(points: Array<{ x: number; y: number | null }>): Pt[][] {
  const out: Pt[][] = []
  let cur: Pt[] = []
  for (const p of points) {
    if (p.y === null || !Number.isFinite(p.y)) {
      if (cur.length) out.push(cur)
      cur = []
    } else cur.push({ x: p.x, y: p.y })
  }
  if (cur.length) out.push(cur)
  return out
}
export const linePath = (r: Pt[]): string => r.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ')
export const areaPath = (r: Pt[], baseY: number): string =>
  `${linePath(r)} L${r[r.length - 1].x.toFixed(1)} ${baseY.toFixed(1)} L${r[0].x.toFixed(1)} ${baseY.toFixed(1)} Z`

/** Standard-x-Domain aus den Datenpunkten ableiten. */
export function domainFromData(...lists: ChartPoint[][]): [XVal, XVal] {
  const xs = lists.flat().map((p) => p.x)
  if (!xs.length) return [0, 1]
  if (isDateVal(xs[0])) {
    const s = (xs as ISODate[]).slice().sort()
    return [s[0], s[s.length - 1]]
  }
  const n = xs as number[]
  return [Math.min(...n), Math.max(...n)]
}

/** x-Ticks für Tagesachsen (n ≤ 8 Tage: jeder Tag als Wochentag, sonst gleichmäßig "24.11."). */
export function dateTicks(from: ISODate, to: ISODate, plotW: number): { ticks: ISODate[]; fmt: (d: ISODate) => string } {
  const n = diffDays(from, to) + 1
  if (n <= 8) {
    const ticks: ISODate[] = []
    for (let i = 0; i < n; i++) ticks.push(addDays(from, i))
    return { ticks, fmt: fmtWeekdayShort }
  }
  const maxLabels = Math.max(2, Math.floor(plotW / 56))
  const steps = [1, 2, 3, 5, 7, 10, 14, 21, 30, 60]
  const step = steps.find((s) => Math.ceil(n / s) <= maxLabels) ?? 60
  const ticks: ISODate[] = []
  for (let i = n - 1; i >= 0; i -= step) ticks.unshift(addDays(from, i))
  return { ticks, fmt: fmtDayMonth }
}

/** Stunden → "06:00". */
export const fmtHour = (h: number): string => `${String(Math.floor(h) % 24).padStart(2, '0')}:00`
/** Dezimalstunden → "06:30". */
export function fmtHourMinute(h: number): string {
  const total = Math.round(h * 60)
  return `${String(Math.floor(total / 60) % 24).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}
export const defaultFmtY = (v: number): string => fmtNum(v, Number.isInteger(v) ? 0 : 1)
