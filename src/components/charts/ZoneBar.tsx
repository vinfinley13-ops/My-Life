import { HR_ZONE_COLORS, HR_ZONE_LABELS, HR_ZONE_RANGES } from '../../lib/zones.ts'
import { fmtMinutes } from '../../lib/format.ts'
import { StackedBar, type StackSegment } from './StackedBar.tsx'

export interface ZoneBarProps {
  /** `zone_seconds` (Länge 6: Zone 0…5) aus daily_metrics/activities. null → Hinweis "Keine Zonendaten". */
  zoneSeconds: number[] | null | undefined
  /** Zone 0 (< 50 % HRR) mit anzeigen (Standard nein: Zonen 1–5). */
  includeZone0?: boolean
  height?: number
  legend?: boolean
}

/** Zeit in Herzfrequenzzonen als gestapelter Balken mit Minuten je Zone. */
export function ZoneBar({ zoneSeconds, includeZone0 = false, height = 16, legend = true }: ZoneBarProps) {
  const zs = zoneSeconds ?? []
  const from = includeZone0 ? 0 : 1
  const data: StackSegment[] = []
  for (let z = from; z <= 5; z++) {
    data.push({ key: `z${z}`, label: HR_ZONE_LABELS[z], hint: HR_ZONE_RANGES[z], value: Math.round((zs[z] ?? 0) / 60), color: HR_ZONE_COLORS[z] })
  }
  const any = data.some((d) => d.value > 0)
  if (!zoneSeconds || !any) return <p className="muted sm">Keine Zonendaten.</p>
  return <StackedBar data={data} height={height} legend={legend} formatValue={fmtMinutes} ariaLabel="Zeit in Herzfrequenzzonen" />
}
