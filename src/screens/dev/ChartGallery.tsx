// Entwickler-Galerie (nur Dev-Server, Route #/dev/charts): zeigt alle Diagramm-Komponenten mit Demo-Daten.
// Dient als lebende Referenz zur Komponenten-README und für Sichtprüfungen.
import { useState } from 'react'
import { AreaChart } from '../../components/charts/AreaChart.tsx'
import { BarChart } from '../../components/charts/BarChart.tsx'
import { EventLegend } from '../../components/charts/EventMarkers.tsx'
import { HalfGauge } from '../../components/charts/HalfGauge.tsx'
import { Heatmap } from '../../components/charts/Heatmap.tsx'
import { LineChart } from '../../components/charts/LineChart.tsx'
import { Sparkline } from '../../components/charts/Sparkline.tsx'
import { StackedBar } from '../../components/charts/StackedBar.tsx'
import { ZoneBar } from '../../components/charts/ZoneBar.tsx'
import { Card } from '../../components/Card.tsx'
import { Chip } from '../../components/Chip.tsx'
import { Loadable } from '../../components/EmptyState.tsx'
import { PageHeader } from '../../components/PageHeader.tsx'
import { Ring } from '../../components/Ring.tsx'
import { Segment } from '../../components/Segment.tsx'
import { StatTile } from '../../components/StatTile.tsx'
import { useData } from '../../data/DataContext.tsx'
import { addDays, todayISO } from '../../lib/dates.ts'
import { fmtDuration } from '../../lib/format.ts'
import { useAsync } from '../../lib/hooks.ts'
import { intradayPoints, pickIntraday } from '../../lib/intraday.ts'
import { dailySeries, movingAverage } from '../../lib/stats.ts'
import {
  RECOVERY_BANDS, SLEEP_STAGE_COLOR, SLEEP_STAGE_LABEL, STRESS_COLOR_STOPS, HR_ZONE_BOUNDS_HRR, recoveryColor,
  recoveryHeatColor, sleepHeatColor, strainHeatColor,
} from '../../lib/zones.ts'

export default function ChartGallery() {
  const data = useData()
  const [days, setDays] = useState<7 | 30 | 90>(30)
  const today = todayISO()
  const from = addDays(today, -(days - 1))
  const q = useAsync(
    async () => {
      const [rows, events, intr] = await Promise.all([
        data.getDailyRange(addDays(today, -364), today),
        data.getEvents(addDays(today, -364), addDays(today, 5)),
        data.getIntraday(addDays(today, -1)),
      ])
      return { rows, events, intr }
    },
    [data, today],
  )
  return (
    <div className="stack">
      <PageHeader title="Diagramm-Galerie" subtitle="Nur Dev-Server · alle Komponenten mit Demo-Daten" />
      <Segment ariaLabel="Zeitraum" value={days} onChange={setDays} options={[{ value: 7, label: '7 Tage' }, { value: 30, label: '30 Tage' }, { value: 90, label: '90 Tage' }]} />
      <Loadable q={q}>
        {({ rows, events, intr }) => {
          const rec = dailySeries(rows, from, today, (r) => r.recovery).map((p) => ({ ...p, color: recoveryColor(p.y) }))
          const recMa = movingAverage(dailySeries(rows, addDays(from, -6), today, (r) => r.recovery)).slice(6)
          const strain = dailySeries(rows, from, today, (r) => r.strain)
          const targets = rows.filter((r) => r.date >= from && r.strain_target_low !== null).map((r) => ({ x: r.date, low: r.strain_target_low as number, high: r.strain_target_high as number }))
          const asleep = dailySeries(rows, from, today, (r) => (r.sleep_asleep_min === null ? null : r.sleep_asleep_min / 60))
          const need = dailySeries(rows, from, today, (r) => (r.sleep_need_min === null ? null : r.sleep_need_min / 60))
          const hrv = dailySeries(rows, from, today, (r) => r.hrv_ms)
          const rhr = dailySeries(rows, from, today, (r) => r.resting_hr)
          const last = rows[rows.length - 1]
          const hr = intradayPoints(pickIntraday(intr, 'hr'))
          const stress = intradayPoints(pickIntraday(intr, 'stress'), 100)
          const heatFrom = addDays(today, -111)
          const weekdayAvg = [0, 1, 2, 3, 4, 5, 6].map((i) => {
            const v = rows.filter((r) => new Date(r.date + 'T00:00:00Z').getUTCDay() === (i + 1) % 7 && r.strain !== null).map((r) => r.strain as number)
            return { x: i, y: v.length ? v.reduce((a, b) => a + b, 0) / v.length : null }
          })
          return (
            <>
              <div className="grid grid-2" style={{ alignItems: 'start' }}>
                <Card title="LineChart · Recovery (Zonenbänder, Marker, 7-Tage-Ø)">
                  <LineChart
                    data={rec} line={false} dots xDomain={[from, today]} yDomain={[0, 100]} yTicks={[0, 33, 66, 100]} bands={RECOVERY_BANDS}
                    events={events} label="Recovery" unit=" %" extra={[{ label: '7-Tage-Ø', data: recMa, color: 'var(--text)', width: 2.5 }]}
                    ariaLabel="Recovery der letzten Tage"
                  />
                  <EventLegend />
                </Card>
                <Card title="BarChart · Strain mit Zielkorridor">
                  <BarChart data={strain} xDomain={[from, today]} yDomain={[0, 21]} yTicks={[0, 7, 14, 21]} corridor={targets} events={events} label="Strain" />
                </Card>
                <Card title="BarChart · Schlaf vs. Bedarf (h)">
                  <BarChart data={asleep.map((p) => ({ ...p, color: 'var(--sleep)' }))} line={need} lineLabel="Bedarf" lineColor="var(--text)" xDomain={[from, today]} yDomain={[0, 10]} yTicks={[0, 4, 8]} events={events} label="Geschlafen" unit=" h" formatY={(v) => v.toFixed(0)} />
                </Card>
                <Card title="LineChart · HRV / Ruhepuls">
                  <LineChart data={hrv} xDomain={[from, today]} color="var(--rec-green)" label="HRV" unit=" ms" events={events} dots={false} />
                  <div style={{ height: 8 }} />
                  <LineChart data={rhr} xDomain={[from, today]} color="var(--rec-red)" label="Ruhepuls" unit=" bpm" events={events} dots={false} height={140} />
                </Card>
                <Card title="LineChart · Herzfrequenz gestern (x = Stunden)">
                  <LineChart data={hr} xDomain={[0, 24]} yDomain={[40, 200]} yTicks={[50, 100, 150, 200]} strokeWidth={1.5} dots={false} color="var(--text)" label="HF" unit=" bpm" bands={HR_ZONE_BOUNDS_HRR.map((b, i) => ({ from: 50 + b * 145, to: i === 4 ? 200 : 50 + HR_ZONE_BOUNDS_HRR[i + 1] * 145, color: 'var(--strain)', opacity: 0.05 + i * 0.05 }))} />
                </Card>
                <Card title="AreaChart · Stress gestern (0–3)">
                  <AreaChart data={stress} xDomain={[0, 24]} yDomain={[0, 3]} yTicks={[0, 1, 2, 3]} colorStops={STRESS_COLOR_STOPS} label="Stress" formatY={(v) => v.toFixed(0)} />
                </Card>
                <Card title="BarChart · kategorial (Strain je Wochentag)">
                  <BarChart categories={['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']} data={weekdayAvg} yDomain={[0, 21]} yTicks={[0, 7, 14, 21]} label="Ø Strain" />
                </Card>
                <Card title="Sparkline · mit Normalband / Tippen">
                  <Sparkline data={hrv.map((p) => p.y)} dates={hrv.map((p) => p.x)} height={48} color="var(--rec-green)" band={{ low: 55, high: 85 }} unit=" ms" />
                  <div style={{ height: 8 }} />
                  <Sparkline data={rhr.map((p) => p.y)} height={36} color="var(--rec-red)" />
                </Card>
                <Card title="StackedBar · Schlafphasen / ZoneBar">
                  <StackedBar
                    data={(['awake', 'light', 'deep', 'rem'] as const).map((s) => ({
                      key: s, label: SLEEP_STAGE_LABEL[s], color: SLEEP_STAGE_COLOR[s],
                      value: (s === 'awake' ? last.sleep_awake_min : s === 'light' ? last.sleep_light_min : s === 'deep' ? last.sleep_deep_min : last.sleep_rem_min) ?? 0,
                    }))}
                    formatValue={(v) => fmtDuration(v)}
                  />
                  <hr className="divider" style={{ margin: '16px 0' }} />
                  <ZoneBar zoneSeconds={rows[rows.length - 2].zone_seconds} />
                </Card>
                <Card title="HalfGauge · Stress 0–3">
                  <HalfGauge value={last.stress_score} colorStops={STRESS_COLOR_STOPS} label="Niedrig" />
                </Card>
                <Card title="Ring-Varianten">
                  <div className="grid-tiles grid-tiles--3">
                    <Ring value={72} max={100} color="var(--rec-green)" unit="%" label="Recovery" badge="vorläufig" />
                    <Ring value={12.4} max={21} display="12,4" color="var(--strain)" label="Strain" target={[10.5, 13.5]} sub="Moderat" />
                    <Ring value={null} max={100} color="var(--sleep)" label="Schlaf" />
                  </div>
                  <div className="row-wrap" style={{ marginTop: 16 }}>
                    <Chip tone="ok">ok</Chip><Chip tone="warn">warn</Chip><Chip tone="alert">alert</Chip><Chip tone="info">info</Chip><Chip tone="sleep">sleep</Chip><Chip>neutral</Chip>
                  </div>
                  <div className="grid-tiles" style={{ marginTop: 16 }}>
                    <StatTile label="HRV" value="68" unit="ms" sub="Ø 14 Tage: 64 ms" />
                    <StatTile label="Leer" value={null} />
                  </div>
                </Card>
              </div>
              <Card title="Heatmap · Recovery / Strain / Schlafleistung (16 Wochen)">
                <div className="stack">
                  <Heatmap data={rows.map((r) => ({ date: r.date, value: r.recovery }))} from={heatFrom} to={today} colorOf={recoveryHeatColor} formatValue={(v) => `${v} %`} legend={[{ label: 'Rot', color: 'var(--rec-red)' }, { label: 'Gelb', color: 'var(--rec-yellow)' }, { label: 'Grün', color: 'var(--rec-green)' }]} />
                  <Heatmap data={rows.map((r) => ({ date: r.date, value: r.strain }))} from={heatFrom} to={today} colorOf={strainHeatColor} formatValue={(v) => v.toFixed(1)} />
                  <Heatmap data={rows.map((r) => ({ date: r.date, value: r.sleep_performance }))} from={heatFrom} to={today} colorOf={sleepHeatColor} formatValue={(v) => `${v} %`} />
                </div>
              </Card>
              <Card title="Heatmap · 12 Monate (Handy-Breite)">
                <Heatmap data={rows.map((r) => ({ date: r.date, value: r.recovery }))} from={addDays(today, -364)} to={today} colorOf={recoveryHeatColor} formatValue={(v) => `${v} %`} />
              </Card>
            </>
          )
        }}
      </Loadable>
    </div>
  )
}
