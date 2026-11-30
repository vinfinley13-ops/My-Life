import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Card } from '../components/Card.tsx'
import { NoDataState, ErrorCard, Loadable, SkeletonCard } from '../components/EmptyState.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { Segment } from '../components/Segment.tsx'
import { BarChart } from '../components/charts/BarChart.tsx'
import { EventLegend } from '../components/charts/EventMarkers.tsx'
import { LineChart } from '../components/charts/LineChart.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays, todayISO } from '../lib/dates.ts'
import { fmtDuration, fmtNum } from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import { dailySeries, mean, movingAverage, type DayPoint } from '../lib/stats.ts'
import {
  RECOVERY_BANDS, SLEEP_COLOR, STRESS_COLOR_STOPS, recoveryColor, stressColor, stressLevelLabel,
} from '../lib/zones.ts'
import type { DailyMetricsRow, EventRow, ISODate } from '../types/db.ts'
import './Trends.css'

type Span = 7 | 30 | 90

const SPANS = [
  { value: 7 as Span, label: '7 Tage' },
  { value: 30 as Span, label: '30 Tage' },
  { value: 90 as Span, label: '90 Tage' },
]

const fmtSleepAxis = (m: number): string => (m % 60 === 0 ? `${m / 60} h` : fmtDuration(m))
const hasValues = (pts: readonly DayPoint[]): boolean => pts.some((p) => p.y !== null)

/** Trends (SPEC 6.3): Segment 7/30/90 Tage, sieben Diagramme untereinander, jedes mit Ereignis-Markern. */
export default function Trends() {
  const data = useData()
  const [days, setDays] = useState<Span>(30)
  const today = todayISO()
  const from = addDays(today, -(days - 1))
  const range = useAsync(() => data.getDailyRange(from, today), [data, from, today])
  const events = useAsync(() => data.getEvents(from, today), [data, from, today])

  return (
    <div className="stack trends">
      <PageHeader title="Trends" subtitle={`Letzte ${days} Tage`} />
      <div className="trends__seg"><Segment ariaLabel="Zeitraum" value={days} onChange={setDays} options={SPANS} /></div>
      <Loadable q={range} skeleton={<><SkeletonCard height={120} /><SkeletonCard height={260} /><SkeletonCard height={220} /></>}>
        {(rows) =>
          rows.length === 0 ? (
            <NoDataState />
          ) : (
            <div className="stack" style={{ opacity: range.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
              <EventsCard events={events.data} error={events.error && !events.data ? events.error : null} onRetry={events.reload} />
              <div className="grid grid-2" style={{ alignItems: 'start' }}>
                <Charts rows={rows} from={from} to={today} days={days} events={events.data ?? []} />
              </div>
            </div>
          )
        }
      </Loadable>
    </div>
  )
}

// ---------------------------------------------------------------------------------------------------------------

function EventsCard({ events, error, onRetry }: { events: EventRow[] | undefined; error: { message: string } | null; onRetry: () => void }) {
  if (error) {
    return <ErrorCard error={{ message: `Ereignisse konnten nicht geladen werden. ${error.message}` }} onRetry={onRetry} />
  }
  const n = events?.length ?? 0
  return (
    <Card
      title="Ereignisse"
      action={<Link to="/events" className="btn btn--link btn--sm" style={{ margin: '-10px -8px' }}>Verwalten</Link>}
    >
      <p className="sm">
        {n === 0
          ? 'Im gewählten Zeitraum gibt es keine Ereignisse. Klausuren, Wettkämpfe, Reisen oder Krankheiten erscheinen hier als Marker in allen Diagrammen.'
          : `${n} ${n === 1 ? 'Ereignis' : 'Ereignisse'} im Zeitraum. Eintägige Ereignisse zeigt eine gestrichelte Linie, mehrtägige ein Band. Tippe auf das Symbol für Details.`}
      </p>
      <EventLegend />
    </Card>
  )
}

function ChartCard({ title, summary, wide, children }: { title: string; summary?: ReactNode; wide?: boolean; children: ReactNode }) {
  return (
    <Card title={title} action={summary ? <span className="trends__sum num">{summary}</span> : undefined} className={wide ? 'span-all' : undefined}>
      {children}
    </Card>
  )
}

const Empty = ({ text }: { text: string }) => <p className="muted trends__empty">{text}</p>

function Charts({ rows, from, to, days, events }: { rows: readonly DailyMetricsRow[]; from: ISODate; to: ISODate; days: Span; events: EventRow[] }) {
  const xDomain: [ISODate, ISODate] = [from, to]
  const series = (pick: (r: DailyMetricsRow) => number | null | undefined) => dailySeries(rows, from, to, pick)

  const recovery = series((r) => r.recovery).map((p) => ({ ...p, color: recoveryColor(p.y) }))
  const strain = series((r) => r.strain)
  const asleep = series((r) => r.sleep_asleep_min)
  const need = series((r) => r.sleep_need_min)
  const hrv = series((r) => r.hrv_ms)
  const rhr = series((r) => r.resting_hr)
  const stress = series((r) => r.stress_score).map((p) => ({ ...p, color: stressColor(p.y) }))
  const steps = series((r) => r.steps)
  const corridor = rows
    .filter((r) => r.date >= from && r.date <= to && r.strain_target_low !== null && r.strain_target_high !== null)
    .map((r) => ({ x: r.date, low: r.strain_target_low as number, high: r.strain_target_high as number }))
  const stepsRef = steps.map((p) => ({ x: p.x, y: 8000 }))

  const avg = (pts: readonly DayPoint[]) => mean(pts.map((p) => p.y))
  const aRec = avg(recovery)
  const aStr = avg(strain)
  const aSleep = avg(asleep)
  const aHrv = avg(hrv)
  const aRhr = avg(rhr)
  const aStress = avg(stress)
  const aSteps = avg(steps)
  const ma = days >= 30

  return (
    <>
      <ChartCard title="Recovery" wide summary={aRec !== null ? `Ø ${fmtNum(aRec, 0)} %` : undefined}>
        {hasValues(recovery) ? (
          <>
            <LineChart
              data={recovery} line={false} dots xDomain={xDomain} yDomain={[0, 100]} yTicks={[0, 33, 66, 100]} bands={RECOVERY_BANDS}
              events={events} label="Recovery" unit=" %" height={220}
              extra={[{ label: '7-Tage-Ø', data: movingAverage(recovery), color: 'var(--text)', width: 2.5 }]}
              ariaLabel={`Recovery der letzten ${days} Tage mit 7-Tage-Mittel und Ereignissen`}
            />
            <p className="trends__legend">
              <span>
                <span className="dot" style={{ background: 'var(--rec-red)' }} /><span className="dot" style={{ background: 'var(--rec-yellow)' }} /><span className="dot" style={{ background: 'var(--rec-green)' }} />
                Tageswert (Zonenfarbe)
              </span>
              <span><svg width="18" height="6" aria-hidden="true"><line x1="0" x2="18" y1="3" y2="3" stroke="var(--text)" strokeWidth="2.5" /></svg>7-Tage-Mittel</span>
            </p>
          </>
        ) : <Empty text="Keine Recovery-Werte im Zeitraum." />}
      </ChartCard>

      <ChartCard title="Strain" summary={aStr !== null ? `Ø ${fmtNum(aStr, 1)}` : undefined}>
        {hasValues(strain) ? (
          <>
            <BarChart
              data={strain} xDomain={xDomain} yDomain={[0, 21]} yTicks={[0, 7, 14, 21]} corridor={corridor} events={events}
              label="Strain" corridorLabel="Ziel" formatY={(v) => fmtNum(v, Number.isInteger(v) ? 0 : 1)}
              ariaLabel={`Strain der letzten ${days} Tage mit Zielkorridor und Ereignissen`}
            />
            <p className="trends__legend">
              <span><span className="dot" style={{ background: 'var(--strain)' }} />Strain</span>
              <span><span className="dot" style={{ background: 'color-mix(in srgb, var(--strain) 40%, transparent)', borderRadius: 2 }} />Zielkorridor</span>
            </p>
          </>
        ) : <Empty text="Keine Strain-Werte im Zeitraum." />}
      </ChartCard>

      <ChartCard title="Schlaf" summary={aSleep !== null ? `Ø ${fmtDuration(aSleep)}` : undefined}>
        {hasValues(asleep) ? (
          <>
            <BarChart
              data={asleep} color={SLEEP_COLOR} line={need} lineColor="var(--text)" lineLabel="Bedarf" label="Geschlafen"
              xDomain={xDomain} yDomain={[0, 600]} yTicks={[0, 180, 360, 540]} formatY={fmtSleepAxis} events={events}
              ariaLabel={`Geschlafene Zeit der letzten ${days} Tage gegen den Schlafbedarf mit Ereignissen`}
            />
            <p className="trends__legend">
              <span><span className="dot" style={{ background: SLEEP_COLOR }} />Geschlafen</span>
              <span><svg width="18" height="6" aria-hidden="true"><line x1="0" x2="18" y1="3" y2="3" stroke="var(--text)" strokeWidth="2" strokeDasharray="4 3" /></svg>Bedarf</span>
            </p>
          </>
        ) : <Empty text="Keine Schlafdaten im Zeitraum." />}
      </ChartCard>

      <ChartCard title="HRV" summary={aHrv !== null ? `Ø ${fmtNum(aHrv, 0)} ms` : undefined}>
        {hasValues(hrv) ? (
          <LineChart
            data={hrv} xDomain={xDomain} color="var(--rec-green)" strokeWidth={1.75} events={events} label="HRV" unit=" ms"
            formatY={(v) => fmtNum(v, 0)} extra={ma ? [{ label: '7-Tage-Ø', data: movingAverage(hrv), color: 'var(--text)', width: 2.25 }] : undefined}
            ariaLabel={`Herzratenvariabilität der letzten ${days} Tage mit Ereignissen`}
          />
        ) : <Empty text="Keine HRV-Werte im Zeitraum." />}
      </ChartCard>

      <ChartCard title="Ruhepuls" summary={aRhr !== null ? `Ø ${fmtNum(aRhr, 0)} bpm` : undefined}>
        {hasValues(rhr) ? (
          <LineChart
            data={rhr} xDomain={xDomain} color="var(--strain)" strokeWidth={1.75} events={events} label="Ruhepuls" unit=" bpm"
            formatY={(v) => fmtNum(v, 0)} extra={ma ? [{ label: '7-Tage-Ø', data: movingAverage(rhr), color: 'var(--text)', width: 2.25 }] : undefined}
            ariaLabel={`Ruhepuls der letzten ${days} Tage mit Ereignissen`}
          />
        ) : <Empty text="Keine Ruhepuls-Werte im Zeitraum." />}
      </ChartCard>

      <ChartCard title="Stress-Score (0–3)" summary={aStress !== null ? `Ø ${fmtNum(aStress, 1)} · ${stressLevelLabel(aStress)}` : undefined}>
        {hasValues(stress) ? (
          <LineChart
            data={stress} xDomain={xDomain} yDomain={[0, 3]} yTicks={[0, 1, 2, 3]} colorStops={STRESS_COLOR_STOPS} strokeWidth={1.75}
            bands={[
              { from: 0, to: 1, color: 'var(--rec-green)', opacity: 0.06 },
              { from: 1, to: 2, color: 'var(--rec-yellow)', opacity: 0.06 },
              { from: 2, to: 3, color: 'var(--stress)', opacity: 0.09 },
            ]}
            events={events} label="Stress" formatY={(v) => fmtNum(v, Number.isInteger(v) ? 0 : 1)}
            ariaLabel={`Stress-Score der letzten ${days} Tage mit Ereignissen`}
          />
        ) : <Empty text="Keine Stress-Werte im Zeitraum." />}
      </ChartCard>

      <ChartCard title="Schritte" summary={aSteps !== null ? `Ø ${fmtNum(aSteps, 0)}` : undefined}>
        {hasValues(steps) ? (
          <>
            <BarChart
              data={steps} color="var(--text-2)" line={stepsRef} lineColor="var(--rec-green)" lineLabel="Richtwert" label="Schritte"
              xDomain={xDomain} events={events} formatY={(v) => fmtNum(v === 0 ? 0 : v, 0)}
              ariaLabel={`Schritte der letzten ${days} Tage mit Richtwert 8.000 und Ereignissen`}
            />
            <p className="trends__legend">
              <span><span className="dot" style={{ background: 'var(--text-2)' }} />Schritte</span>
              <span><svg width="18" height="6" aria-hidden="true"><line x1="0" x2="18" y1="3" y2="3" stroke="var(--rec-green)" strokeWidth="2" strokeDasharray="4 3" /></svg>Richtwert 8.000</span>
            </p>
          </>
        ) : <Empty text="Keine Schrittdaten im Zeitraum." />}
      </ChartCard>
    </>
  )
}
