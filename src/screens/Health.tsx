import { useState } from 'react'
import { ApproxNote } from '../components/ScoringInfo.tsx'
import { AreaChart } from '../components/charts/AreaChart.tsx'
import { BarChart } from '../components/charts/BarChart.tsx'
import { EventLegend } from '../components/charts/EventMarkers.tsx'
import { HalfGauge } from '../components/charts/HalfGauge.tsx'
import { Sparkline } from '../components/charts/Sparkline.tsx'
import { Card } from '../components/Card.tsx'
import { Chip } from '../components/Chip.tsx'
import { DateNav } from '../components/DateNav.tsx'
import { ErrorCard, NoDataState, SkeletonCard } from '../components/EmptyState.tsx'
import { Icon, type IconName } from '../components/Icon.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays, todayISO } from '../lib/dates.ts'
import { eventEnd } from '../lib/eventTypes.ts'
import { DATA_FLAG_TEXT } from '../lib/zones.ts'
import { fmtDateLong, fmtNum, fmtRange } from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import { intradayPoints, pickIntraday, type HourPoint } from '../lib/intraday.ts'
import { dailySeries } from '../lib/stats.ts'
import {
  HEALTH_METRICS, HEALTH_STATUS_COLOR, HEALTH_STATUS_LABEL, STRESS_COLOR_STOPS, STRESS_LEVEL_COLOR, STRESS_LEVEL_LABEL,
  stressColor, stressLevel, stressLevelLabel,
} from '../lib/zones.ts'
import type { DailyMetricsRow, EventRow, HealthFlag, HealthStatus, ISODate } from '../types/db.ts'
import './Health.css'

type MetricKey = (typeof HEALTH_METRICS)[number]['key']

const PICK: Record<MetricKey, (r: DailyMetricsRow) => number | null> = {
  hrv: (r) => r.hrv_ms,
  resting_hr: (r) => r.resting_hr,
  respiration: (r) => r.respiration_rate,
  spo2: (r) => r.spo2_avg,
}
/** Auffällige Richtung je Kennzahl (SPEC 5.7). */
const DIRECTION: Record<MetricKey, string> = {
  hrv: 'Auffällig bei zu niedrigen Werten',
  resting_hr: 'Auffällig bei zu hohen Werten',
  respiration: 'Auffällig bei zu hohen Werten',
  spo2: 'Auffällig bei zu niedrigen Werten (unter 90 % deutlich)',
}
const STATUS_ICON: Record<HealthStatus, IconName> = { ok: 'check', warn: 'alert', alert: 'alert', insufficient: 'info' }

const STRESS_BANDS = [
  { from: 0, to: 1, color: 'var(--rec-green)', opacity: 0.07 },
  { from: 1, to: 2, color: 'var(--rec-yellow)', opacity: 0.07 },
  { from: 2, to: 3, color: 'var(--stress)', opacity: 0.1 },
]

/** Mittelt eine Tagesreihe in Blöcke (Stunden), damit die Fläche ruhig aussieht; Lücken bleiben Lücken. */
function bucketHours(points: readonly HourPoint[], bucketH: number): HourPoint[] {
  const out: HourPoint[] = []
  const nB = Math.ceil(24 / bucketH)
  for (let b = 0; b < nB; b++) {
    const lo = b * bucketH
    const vals = points.filter((p) => p.y !== null && p.x >= lo && p.x < lo + bucketH).map((p) => p.y as number)
    out.push({ x: lo + bucketH / 2, y: vals.length ? vals.reduce((a, c) => a + c, 0) / vals.length : null })
  }
  return out
}

/** Health & Stress (SPEC 6.3): Health-Monitor gegen persönliche Normalbereiche und Stress-Monitor 0–3. */
export default function Health() {
  const data = useData()
  const today = todayISO()
  const [date, setDate] = useState<ISODate>(today)
  // Ergebnisse tragen ihr Datum, damit beim Tageswechsel keine Werte des alten Tages unter dem neuen Datum stehen
  const rangeQ = useAsync(async () => ({ date, rows: await data.getDailyRange(addDays(date, -29), date) }), [data, date])
  const intradayQ = useAsync(async () => ({ date, rows: await data.getIntraday(date) }), [data, date])
  const eventsQ = useAsync(async () => ({ date, rows: await data.getEvents(addDays(date, -29), date) }), [data, date])
  const fresh = <T extends { date: ISODate }>(d: T | undefined): T | undefined => (d && d.date === date ? d : undefined)
  const range = { ...rangeQ, data: fresh(rangeQ.data)?.rows }
  const intraday = { ...intradayQ, data: fresh(intradayQ.data)?.rows }
  const events = { ...eventsQ, data: fresh(eventsQ.data)?.rows }

  const rows = range.data
  const row = rows?.find((r) => r.date === date) ?? null

  return (
    <div className="stack">
      <PageHeader title="Health & Stress" subtitle="Normalbereiche und Stress-Monitor" />
      <DateNav date={date} onChange={setDate} />
      {range.error && !rows ? (
        <ErrorCard error={range.error} onRetry={range.reload} />
      ) : !rows ? (
        <>
          <SkeletonCard height={360} />
          <SkeletonCard height={300} />
        </>
      ) : rows.length === 0 ? (
        <NoDataState />
      ) : !row ? (
        <Card>
          <p className="muted">
            {date === today ? 'Für heute liegen noch keine Daten vor. Der Sync läuft mehrmals täglich.' : 'Für diesen Tag liegen keine Daten vor.'}
          </p>
          <div style={{ marginTop: 'var(--sp-3)' }}>
            <button type="button" className="btn btn--secondary btn--sm" onClick={() => setDate(addDays(date, date === today ? -1 : 1))}>
              {date === today ? 'Gestern ansehen' : 'Nächsten Tag ansehen'}
            </button>
          </div>
        </Card>
      ) : (
        <div className="grid grid-2 health__cols" style={{ opacity: range.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
          <HealthMonitor row={row} rows={rows} date={date} events={events.data ?? []} />
          <StressMonitor
            row={row} rows={rows} date={date}
            intraday={intraday.data ? { points: intradayPoints(pickIntraday(intraday.data, 'stress'), 100) } : null}
            intradayError={intraday.error ? intraday.error.message : null}
            events={(events.data ?? []).filter((e) => eventEnd(e) >= addDays(date, -13))}
          />
        </div>
      )}
      <ApproxNote topic="stress" />
    </div>
  )
}

// ---------- Health-Monitor ----------

function HealthMonitor({ row, rows, date, events }: { row: DailyMetricsRow; rows: DailyMetricsRow[]; date: ISODate; events: EventRow[] }) {
  const flags = row.health_flags ?? []
  const flagged = flags.filter((f) => f.status === 'warn' || f.status === 'alert')
  const overall: { tone: 'ok' | 'warn' | 'alert' | 'neutral'; text: string; icon: IconName } =
    row.health_status === 'ok'
      ? { tone: 'ok', text: 'Alle Werte unauffällig', icon: 'check' }
      : row.health_status === 'warn' || row.health_status === 'alert'
        ? {
            tone: flagged.some((f) => f.status === 'alert') ? 'alert' : 'warn',
            text: flagged.length === 1 ? '1 Wert auffällig' : `${flagged.length} Werte auffällig`,
            icon: 'alert',
          }
        : { tone: 'neutral', text: 'Noch zu wenig Daten', icon: 'info' }
  return (
    <Card title="Health-Monitor">
      <div className="health__overall"><Chip tone={overall.tone} icon={<Icon name={overall.icon} />}>{overall.text}</Chip></div>
      <p className="sm health__intro">
        Deine Werte im Vergleich zu deinem persönlichen Normalbereich der letzten 30 Tage ({fmtDateLong(date)}).
      </p>
      <ul className="health__list">
        {HEALTH_METRICS.map((m) => (
          <MetricRow key={m.key} metric={m} flag={flags.find((f) => f.metric === m.key)} row={row} rows={rows} date={date} events={events} />
        ))}
      </ul>
      {events.length ? <EventLegend types={Array.from(new Set(events.map((e) => e.type)))} /> : null}
      <p className="health__disclaimer">
        <Icon name="info" size={16} />
        <span>Keine medizinische Diagnose. Bei anhaltenden Auffälligkeiten ärztlich abklären.</span>
      </p>
    </Card>
  )
}

function MetricRow({ metric, flag, row, rows, date, events }: { metric: (typeof HEALTH_METRICS)[number]; flag: HealthFlag | undefined; row: DailyMetricsRow; rows: DailyMetricsRow[]; date: ISODate; events: EventRow[] }) {
  const key = metric.key as MetricKey
  const value = flag?.value ?? PICK[key](row)
  const status: HealthStatus = flag ? flag.status : 'insufficient'
  const hasRange = !!flag && flag.low !== null && flag.high !== null && status !== 'insufficient'
  const color = HEALTH_STATUS_COLOR[status]
  const series = dailySeries(rows, addDays(date, -29), date, PICK[key])
  const hasSeries = series.some((p) => p.y !== null)
  // Das Band ist der übliche Bereich der letzten 30 Tage. Auffällig wird nur die kritische Richtung
  // (z. B. HRV zu niedrig), ein Wert auf der anderen Seite bleibt "unauffällig", liegt aber außerhalb des Bandes.
  const outside: 'below' | 'above' | null =
    hasRange && status === 'ok' && value !== null && flag?.low != null && flag?.high != null
      ? value < flag.low ? 'below' : value > flag.high ? 'above' : null
      : null
  return (
    <li className="health__row" data-metric={key} data-status={status}>
      <div className="health__top">
        <span className={`health__icon health__icon--${status}`} role="img" aria-label={HEALTH_STATUS_LABEL[status]} style={{ color }}>
          <Icon name={STATUS_ICON[status]} size={20} />
        </span>
        <div className="health__name">
          <span className="label">{metric.label}</span>
          <span className="health__status" style={{ color: status === 'insufficient' ? 'var(--text-2)' : color }}>{HEALTH_STATUS_LABEL[status]}</span>
        </div>
        <div className="health__value num">
          {fmtNum(value, metric.digits)}
          {value !== null ? <span className="unit">{metric.unit}</span> : null}
        </div>
      </div>
      <div className="health__range sm">
        {hasRange ? (
          <>
            Normalbereich <strong className="num">{fmtRange(flag?.low, flag?.high, metric.digits)} {metric.unit}</strong>
            {outside ? <span className="health__outside"> · heute {outside === 'below' ? 'unter' : 'über'} dem Band, aber in der unkritischen Richtung</span> : null}
          </>
        ) : (
          <>Normalbereich: noch zu wenig Daten (mindestens 7 Tage)</>
        )}
      </div>
      {hasSeries ? (
        <Sparkline
          data={series.map((p) => p.y)} dates={series.map((p) => p.x)} height={46}
          band={hasRange ? { low: flag?.low ?? null, high: flag?.high ?? null } : null} events={events}
          color={status === 'insufficient' || status === 'ok' ? 'var(--text)' : color} unit={` ${metric.unit}`}
          formatY={(v) => fmtNum(v, metric.digits)} ariaLabel={`${metric.label}, letzte 30 Tage`}
        />
      ) : (
        <p className="xs">Kein Verlauf vorhanden.</p>
      )}
      <div className="xs health__dir">{DIRECTION[key]}{hasSeries ? ' · graues Band = Normalbereich, 30 Tage' : ''}</div>
    </li>
  )
}

// ---------- Stress-Monitor ----------

function StressMonitor({ row, rows, date, intraday, intradayError, events }: {
  row: DailyMetricsRow; rows: DailyMetricsRow[]; date: ISODate
  intraday: { points: HourPoint[] } | null; intradayError: string | null
  events: EventRow[]
}) {
  const score = row.stress_score
  const level = stressLevel(score)
  const from = addDays(date, -13)
  const bars = dailySeries(rows, from, date, (r) => r.stress_score).map((p) => ({ ...p, color: stressColor(p.y) }))
  const hasBars = bars.some((p) => p.y !== null)
  const flags = row.data_flags ?? []
  const day = intraday ? bucketHours(intraday.points, 0.5) : []
  const hasDay = day.some((p) => p.y !== null)
  return (
    <Card title="Stress-Monitor" action={level ? <Chip color={STRESS_LEVEL_COLOR[level]}>{STRESS_LEVEL_LABEL[level]}</Chip> : null}>
      <p className="sm health__intro">Skala 0–3 im Vergleich zu deiner 14-Tage-Baseline: 0 = sehr niedrig, 3 = persönlicher Spitzenstress.</p>
      <HalfGauge
        value={score} colorStops={STRESS_COLOR_STOPS} color={score === null ? undefined : stressColor(score)} label={stressLevelLabel(score)}
        ariaLabel={`Stress-Score ${fmtNum(score, 1)} von 3, ${stressLevelLabel(score)}`}
      />
      <div className="health__levels" aria-label="Einordnung">
        {(['low', 'medium', 'high'] as const).map((l) => (
          <span key={l} className={`health__level${level === l ? ' is-on' : ''}`}>
            <span className="dot" style={{ background: STRESS_LEVEL_COLOR[l] }} aria-hidden="true" />
            {STRESS_LEVEL_LABEL[l]} <span className="faint">{l === 'low' ? '0–1' : l === 'medium' ? '1–2' : '2–3'}</span>
          </span>
        ))}
      </div>
      {score === null ? (
        <p className="sm" style={{ marginTop: 'var(--sp-3)' }}>
          Für diesen Tag gibt es keinen Stress-Score.{flags.includes('no_stress_series') ? ` ${DATA_FLAG_TEXT.no_stress_series}.` : ''}
        </p>
      ) : null}

      <div className="health__minutes">
        <div>
          <div className="label">Minuten „hoch“</div>
          <div className="xl num" data-testid="stress-high-min">
            {row.stress_high_min === null ? '–' : fmtNum(row.stress_high_min)}
            {row.stress_high_min !== null ? <span className="unit">min</span> : null}
          </div>
        </div>
        <p className="sm">Zeit an diesem Tag mit Stress-Wert ab 2 (Spitzenbereich).</p>
      </div>

      <h3 className="label health__sub">Tagesverlauf</h3>
      {intradayError ? (
        <p className="sm">Tagesverlauf konnte nicht geladen werden: {intradayError}</p>
      ) : !intraday ? (
        <SkeletonCard height={160} />
      ) : hasDay ? (
        <AreaChart
          data={day} xDomain={[0, 24]} yDomain={[0, 3]} yTicks={[0, 1, 2, 3]} xTicks={[0, 6, 12, 18, 24]} height={170}
          colorStops={STRESS_COLOR_STOPS} label="Stress" formatY={(v) => fmtNum(v, 1)} ariaLabel="Stress-Tagesverlauf"
        />
      ) : (
        <p className="sm">Für diesen Tag liegt kein Stressverlauf vor (Verläufe sind nur für die letzten Tage gespeichert).</p>
      )}

      <h3 className="label health__sub">Letzte 14 Tage</h3>
      {hasBars ? (
        <>
          <BarChart
            data={bars} xDomain={[from, date]} yDomain={[0, 3]} yTicks={[0, 1, 2, 3]} height={160} bands={STRESS_BANDS} events={events}
            label="Stress" formatY={(v) => fmtNum(v, 1)} ariaLabel="Stress-Score der letzten 14 Tage"
          />
          {events.length ? <EventLegend /> : null}
        </>
      ) : (
        <p className="sm">Keine Stress-Scores in den letzten 14 Tagen.</p>
      )}
    </Card>
  )
}
