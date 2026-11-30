import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { useSettings } from '../app/SettingsContext.tsx'
import { Banner } from '../components/Banner.tsx'
import { Card } from '../components/Card.tsx'
import { DateNav } from '../components/DateNav.tsx'
import { Loadable, SkeletonCard } from '../components/EmptyState.tsx'
import { Icon } from '../components/Icon.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { Ring } from '../components/Ring.tsx'
import { ApproxNote } from '../components/ScoringInfo.tsx'
import { BarChart } from '../components/charts/BarChart.tsx'
import { EventLegend } from '../components/charts/EventMarkers.tsx'
import { LineChart } from '../components/charts/LineChart.tsx'
import { ZoneBar } from '../components/charts/ZoneBar.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays } from '../lib/dates.ts'
import { DASH, fmtDurationSec, fmtMinutes, fmtNum, fmtRange, fmtStrain, fmtTime } from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import { intradayPoints, pickIntraday } from '../lib/intraday.ts'
import { dailySeries, maxOf, minOf } from '../lib/stats.ts'
import {
  STRAIN_COLOR, STRAIN_ZONE_LABEL, TARGET_STATUS_LABEL, strainZone, strainZoneLabel, targetStatus,
} from '../lib/zones.ts'
import type { DailyMetricsRow, EventRow, ISODate, SettingsRow } from '../types/db.ts'
import { activityIcon, activityName } from './activityUi.ts'
import { FlagChips, HrZoneLegend, InvalidDate, MissingDay, ScoringInfoButton, useDayRoute } from './dayDetail.tsx'
import { hrZoneBands, hrZoneInfo } from './hrZones.ts'

/** Strain-Detail (SPEC 6.3): Ring 0–21 mit Zielkorridor, HF-Tagesverlauf mit Zonenbändern, Zeit in Zonen, Aktivitäten, 14-Tage-Balken. */
export default function Strain() {
  const data = useData()
  const { settings } = useSettings()
  const { date, today, invalid, setDate } = useDayRoute('strain')
  const from = addDays(date, -13)
  const range = useAsync(() => data.getDailyRange(from, date), [data, from, date])
  const events = useAsync(() => data.getEvents(from, date), [data, from, date])

  return (
    <div className="stack">
      <PageHeader title="Strain" back="/" right={<ScoringInfoButton topic="strain" />} />
      {invalid ? null : <DateNav date={date} onChange={setDate} />}
      {invalid ? (
        <InvalidDate setDate={setDate} />
      ) : (
        <Loadable q={range} skeleton={<><SkeletonCard height={260} /><SkeletonCard height={240} /></>}>
          {(rows) => {
            const row = rows.find((r) => r.date === date)
            if (!row) return <MissingDay date={date} today={today} rows={rows} setDate={setDate} />
            const fallback = row.strain_source === 'activities_fallback' || (row.data_flags ?? []).includes('no_hr_series')
            return (
              <div className="stack" style={{ opacity: range.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
                {row.strain_source === 'activities_fallback' ? (
                  <Banner tone="info">Ohne HF-Tagesverlauf aus Aktivitäten geschätzt</Banner>
                ) : null}
                <div className="grid grid-2" style={{ alignItems: 'start' }}>
                  <HeroCard row={row} />
                  <ZonesCard row={row} fallback={fallback} />
                  <HrCard rows={rows} date={date} settings={settings} fallback={fallback} />
                  <ActivitiesCard date={date} />
                  <HistoryCard rows={rows} from={from} date={date} events={events.data ?? []} eventsFailed={!!events.error && !events.data} />
                </div>
              </div>
            )
          }}
        </Loadable>
      )}
      <ApproxNote topic="strain" />
    </div>
  )
}

// ---------------------------------------------------------------------------------------------------------------

function HeroCard({ row }: { row: DailyMetricsRow }) {
  const flags = row.data_flags ?? []
  const low = row.strain_target_low
  const high = row.strain_target_high
  const target: [number, number] | null = low !== null && high !== null ? [low, high] : null
  const status = targetStatus(row.strain, low, high)
  const statusColor = status === 'within' ? 'var(--ok)' : status === 'above' ? 'var(--warn)' : 'var(--text-2)'
  const zone = strainZone(row.strain)

  if (row.strain === null) {
    return (
      <section className="card dd-hero" aria-label="Strain">
        <div className="dd-hero__ring">
          <Ring value={null} max={21} color={STRAIN_COLOR} label="Strain" ariaLabel="Strain: keine Angabe" target={target} />
        </div>
        <div className="dd-hero__text">
          <p className="dd-hero__state">Strain nicht berechenbar</p>
          <p className="dd-hero__lead muted">
            {flags.includes('no_hr_series')
              ? 'Weder ein Herzfrequenz-Tagesverlauf noch Aktivitäten mit Herzfrequenzdaten liegen vor.'
              : 'Für diesen Tag liegen keine Herzfrequenzdaten vor.'}
          </p>
          {target ? <p className="sm">Strain-Ziel: {fmtRange(target[0], target[1], 1)}</p> : null}
        </div>
      </section>
    )
  }

  return (
    <section className="card dd-hero" style={{ ['--glow' as string]: STRAIN_COLOR } as CSSProperties} aria-label="Strain">
      <div className="dd-hero__ring">
        <Ring
          value={row.strain} max={21} display={fmtStrain(row.strain)} color={STRAIN_COLOR} label="Strain"
          sub={strainZoneLabel(row.strain)} target={target}
        />
      </div>
      <div className="dd-hero__text">
        <p className="dd-hero__state" style={{ color: STRAIN_COLOR }}>{zone ? STRAIN_ZONE_LABEL[zone] : DASH}</p>
        {target ? (
          <p className="dd-hero__lead">
            Zielkorridor <strong className="num">{fmtRange(target[0], target[1], 1)}</strong>
            {status ? <> · <span style={{ color: statusColor, fontWeight: 'var(--fw-semi)' }}>{TARGET_STATUS_LABEL[status]}</span></> : null}
          </p>
        ) : (
          <p className="dd-hero__lead muted">Strain-Ziel erscheint, sobald eine Recovery vorliegt.</p>
        )}
        <p className="sm">Das Ziel passt zur Recovery dieses Morgens. Der Bogen im Ring zeigt den Zielkorridor.</p>
        <p className="xs">Leicht 0–9 · Moderat 10–13 · Hoch 14–17 · All Out 18–21{row.trimp !== null ? ` · TRIMP ${fmtNum(row.trimp, 0)}` : ''}</p>
        <FlagChips flags={flags} only={['hr_series_sparse', 'max_hr_estimated']} />
      </div>
    </section>
  )
}

function ZonesCard({ row, fallback }: { row: DailyMetricsRow; fallback: boolean }) {
  const zs = row.zone_seconds
  const total = zs ? zs.slice(1, 6).reduce((a, b) => a + (b ?? 0), 0) / 60 : null
  return (
    <Card title="Zeit in Zonen">
      <ZoneBar zoneSeconds={zs} />
      {fallback && !(total && total > 0) ? <p className="dd-note">Ohne HF-Tagesverlauf lassen sich keine Zonenzeiten bestimmen.</p> : null}
      {zs && total !== null && total > 0 ? (
        <p className="dd-note">Zeit in den Zonen 1–5 insgesamt: <strong className="num" style={{ color: 'var(--text)' }}>{fmtMinutes(total)}</strong>. Zone 0 (unter 50 % der Herzfrequenzreserve) wird nicht gezählt.</p>
      ) : null}
    </Card>
  )
}

function HrCard({ rows, date, settings, fallback }: { rows: readonly DailyMetricsRow[]; date: ISODate; settings: SettingsRow | null; fallback: boolean }) {
  const data = useData()
  const q = useAsync(() => data.getIntraday(date), [data, date])
  return (
    <Card title="Herzfrequenz im Tagesverlauf" className="span-all">
      <Loadable q={q} skeleton={<SkeletonCard height={220} />}>
        {(intr) => {
          const pts = intradayPoints(pickIntraday(intr, 'hr'))
          const vals = pts.map((p) => p.y)
          const lo = minOf(vals)
          const hi = maxOf(vals)
          if (lo === null || hi === null) {
            return (
              <p className="muted">
                {fallback
                  ? 'Für diesen Tag liegt kein HF-Tagesverlauf vor – der Strain wurde aus den Aktivitäten geschätzt.'
                  : 'Für diesen Tag ist kein HF-Tagesverlauf gespeichert.'}
              </p>
            )
          }
          const info = hrZoneInfo(rows, date, settings)
          const y0 = Math.min(40, Math.floor(lo / 10) * 10)
          const y1 = Math.ceil((Math.max(hi, info.hrMax) + 2) / 10) * 10
          return (
            <>
              <LineChart
                data={pts} xDomain={[0, 24]} yDomain={[y0, y1]} bands={hrZoneBands(info, y0, y1)} color="var(--text)" strokeWidth={1.4}
                dots={false} label="Herzfrequenz" unit=" bpm" height={230}
                ariaLabel="Herzfrequenz im Tagesverlauf mit Zonenbändern"
              />
              <HrZoneLegend info={info} />
              <p className="dd-chart-note">
                Zonengrenzen in bpm, nach Herzfrequenzreserve (Ruhepuls Ø 14 Tage: {fmtNum(info.rhr, 0)} bpm, max. Herzfrequenz: {fmtNum(info.hrMax, 0)} bpm
                {info.maxEstimated ? ', geschätzt' : ''}) – eigene Annahme.
              </p>
            </>
          )
        }}
      </Loadable>
    </Card>
  )
}

function ActivitiesCard({ date }: { date: ISODate }) {
  const data = useData()
  const q = useAsync(() => data.getActivities(date, date), [data, date])
  return (
    <Card title="Aktivitäten des Tages" action={<Link to="/activities" className="btn btn--link btn--sm" style={{ margin: '-10px -8px' }}>Alle</Link>}>
      <Loadable q={q} skeleton={<SkeletonCard height={90} />}>
        {(acts) =>
          acts.length === 0 ? (
            <p className="muted">Keine Aktivitäten an diesem Tag.</p>
          ) : (
            <div>
              {acts.map((a) => (
                <Link key={a.garmin_activity_id} to={`/activities/${a.garmin_activity_id}`} className="dd-act">
                  <span className="list__icon"><Icon name={activityIcon(a.type_key)} /></span>
                  <span className="list__text">
                    <span className="list__title" style={{ display: 'block' }}>{activityName(a)}</span>
                    <span className="list__sub" style={{ display: 'block' }}>{fmtTime(a.start_at)} · {fmtDurationSec(a.duration_s)}</span>
                  </span>
                  <span className="dd-act__strain">
                    <strong>{fmtStrain(a.strain_activity)}</strong>
                    <span>{a.strain_share_pct !== null ? `${fmtNum(a.strain_share_pct, 0)} % des Tages` : 'Strain'}</span>
                  </span>
                  <Icon name="chevron-right" className="list__chev" />
                </Link>
              ))}
            </div>
          )
        }
      </Loadable>
    </Card>
  )
}

function HistoryCard({ rows, from, date, events, eventsFailed }: { rows: readonly DailyMetricsRow[]; from: ISODate; date: ISODate; events: EventRow[]; eventsFailed: boolean }) {
  const pts = dailySeries(rows, from, date, (r) => r.strain).map((p) => ({ ...p, color: p.x === date ? 'var(--strain)' : 'var(--zone-2)' }))
  const corridor = rows
    .filter((r) => r.strain_target_low !== null && r.strain_target_high !== null)
    .map((r) => ({ x: r.date, low: r.strain_target_low as number, high: r.strain_target_high as number }))
  const has = pts.some((p) => p.y !== null)
  return (
    <Card title="Strain – 14 Tage gegen Ziel">
      {has ? (
        <>
          <BarChart
            data={pts} xDomain={[from, date]} yDomain={[0, 21]} yTicks={[0, 7, 14, 21]} corridor={corridor} events={events}
            label="Strain" corridorLabel="Ziel" height={200} formatY={(v) => fmtNum(v, Number.isInteger(v) ? 0 : 1)}
            ariaLabel="Strain der letzten 14 Tage gegen den Zielkorridor"
          />
          <ul className="event-legend" aria-label="Legende">
            <li className="event-legend__item"><span className="dot" style={{ background: 'var(--strain)' }} />Strain</li>
            <li className="event-legend__item"><span className="dot" style={{ background: 'color-mix(in srgb, var(--strain) 40%, transparent)', borderRadius: 2 }} />Zielkorridor</li>
          </ul>
          {events.length ? <EventLegend types={Array.from(new Set(events.map((e) => e.type)))} /> : null}
          {eventsFailed ? <p className="dd-chart-note">Ereignisse konnten nicht geladen werden.</p> : null}
        </>
      ) : (
        <p className="muted">In den letzten 14 Tagen liegen keine Strain-Werte vor.</p>
      )}
    </Card>
  )
}
