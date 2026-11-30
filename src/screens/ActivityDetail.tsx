import { Link, useParams } from 'react-router-dom'
import { useSettings } from '../app/SettingsContext.tsx'
import { Card } from '../components/Card.tsx'
import { Chip } from '../components/Chip.tsx'
import { EmptyState, Loadable, SkeletonCard } from '../components/EmptyState.tsx'
import { Icon } from '../components/Icon.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { StatTile } from '../components/StatTile.tsx'
import { LineChart } from '../components/charts/LineChart.tsx'
import { ZoneBar } from '../components/charts/ZoneBar.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays, hoursSinceLocalMidnight } from '../lib/dates.ts'
import {
  DASH, fmtDateShort, fmtDateTime, fmtDistance, fmtDurationSec, fmtInt, fmtNum, fmtStrain, fmtTime,
} from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import { intradayPoints, pickIntraday, sliceHours } from '../lib/intraday.ts'
import { maxOf, minOf } from '../lib/stats.ts'
import type { ActivityRow, DailyMetricsRow } from '../types/db.ts'
import { activityName, activityTypeLabel, zoneSourceShort, zoneSourceText } from './activityUi.ts'
import { HrZoneLegend } from './dayDetail.tsx'
import { hrZoneBands, hrZoneInfo } from './hrZones.ts'
import './DayDetail.css'

/** Aktivitäts-Detail (SPEC 6.3): Kennzahlen, Zonenbalken, HF-Verlauf im Aktivitätsfenster, Strain-Anteil am Tag, Quelle der Zonen. */
export default function ActivityDetail() {
  const { id } = useParams()
  const data = useData()
  const num = Number(id)
  const valid = id !== undefined && /^\d+$/.test(id) && Number.isSafeInteger(num)
  const q = useAsync(() => (valid ? data.getActivity(num) : Promise.resolve(null)), [data, id])
  const a = q.data

  return (
    <div className="stack">
      <PageHeader
        title={a ? activityName(a) : 'Aktivität'} back="/activities"
        subtitle={a ? (activityName(a) === activityTypeLabel(a.type_key) ? fmtDateTime(a.start_at) : `${activityTypeLabel(a.type_key)} · ${fmtDateTime(a.start_at)}`) : undefined}
      />
      <Loadable q={q} skeleton={<><SkeletonCard height={180} /><SkeletonCard height={200} /></>}>
        {(act) =>
          act ? (
            <Detail a={act} />
          ) : (
            <EmptyState
              title="Aktivität nicht gefunden" icon="activities"
              action={<Link to="/activities" className="btn btn--secondary btn--sm">Zur Übersicht</Link>}
            >
              {valid ? 'Diese Aktivität ist nicht (mehr) gespeichert.' : 'Die Adresse enthält keine gültige Aktivitäts-Nummer.'}
            </EmptyState>
          )
        }
      </Loadable>
    </div>
  )
}

function Detail({ a }: { a: ActivityRow }) {
  const data = useData()
  const { settings } = useSettings()
  const from = addDays(a.date, -13)
  const days = useAsync(() => data.getDailyRange(from, a.date), [data, from, a.date])
  const intr = useAsync(() => data.getIntraday(a.date), [data, a.date])
  const dayRow = days.data?.find((r) => r.date === a.date) ?? null

  return (
    <div className="grid grid-2" style={{ alignItems: 'start' }}>
      <section className="span-all">
        <div className="dd-tiles dd-tiles--4">
          <StatTile label="Dauer" value={a.duration_s !== null ? fmtDurationSec(a.duration_s) : null} />
          <StatTile label="Start" value={fmtTime(a.start_at)} sub={fmtDateShort(a.date)} />
          <StatTile label="Ø Herzfrequenz" value={a.avg_hr !== null ? fmtInt(a.avg_hr) : null} unit="bpm" />
          <StatTile label="Max. Herzfrequenz" value={a.max_hr !== null ? fmtInt(a.max_hr) : null} unit="bpm" />
          <StatTile label="Kalorien" value={a.kcal !== null ? fmtInt(a.kcal) : null} unit="kcal" />
          <StatTile label="Distanz" value={a.distance_m !== null && a.distance_m > 0 ? fmtDistance(a.distance_m) : null} />
          <StatTile label="Strain der Einheit" value={a.strain_activity !== null ? fmtStrain(a.strain_activity) : null} color="var(--strain)" sub="Skala 0–21" />
          <StatTile label="Anteil am Tag" value={a.strain_share_pct !== null ? fmtNum(a.strain_share_pct, 0) : null} unit="%" sub="der Tagesbelastung" />
        </div>
      </section>

      <Card title="Zeit in Zonen">
        <ZoneBar zoneSeconds={a.zone_seconds} />
        <div className="chip-row" style={{ marginTop: 'var(--sp-3)' }}>
          <Chip tone={a.zone_source === 'hr_series' ? 'ok' : 'neutral'} icon={<Icon name="info" size={14} />}>
            Quelle der Zonen: {zoneSourceShort(a.zone_source)}
          </Chip>
        </div>
        <p className="dd-note">{zoneSourceText(a.zone_source)}</p>
      </Card>

      <ShareCard a={a} dayRow={dayRow} loading={days.loading && !days.data} />

      <Card title="Herzfrequenz während der Einheit" className="span-all">
        <Loadable q={intr} skeleton={<SkeletonCard height={220} />}>
          {(rows) => {
            const startH = hoursSinceLocalMidnight(a.start_at, a.date)
            const endH = startH + (a.duration_s ?? 0) / 3600
            const hr = pickIntraday(rows, 'hr')
            const pts = sliceHours(intradayPoints(hr), startH, endH)
            const vals = pts.map((p) => p.y)
            const lo = minOf(vals)
            const hi = maxOf(vals)
            if (lo === null || hi === null || pts.filter((p) => p.y !== null).length < 2 || !(endH > startH)) {
              return (
                <p className="muted">
                  {hr
                    ? 'Für diese Einheit liegen keine Herzfrequenzwerte im Tagesverlauf vor.'
                    : 'Für diesen Tag ist kein Herzfrequenz-Tagesverlauf gespeichert, daher gibt es keinen Verlauf für diese Einheit.'}
                </p>
              )
            }
            const info = hrZoneInfo(days.data ?? [], a.date, settings)
            const y0 = Math.max(30, Math.floor((lo - 5) / 10) * 10)
            const y1 = Math.ceil((Math.max(hi, info.hrMax) + 2) / 10) * 10
            const xTicks = clockTicks(startH, endH)
            return (
              <>
                <LineChart
                  data={pts} xDomain={[startH, endH]} yDomain={[y0, y1]} bands={hrZoneBands(info, y0, y1)} color="var(--text)"
                  strokeWidth={1.6} dots={false} label="Herzfrequenz" unit=" bpm" height={220} xTicks={xTicks}
                  formatX={(x) => fmtClock(x as number)} ariaLabel="Herzfrequenz im Zeitfenster der Aktivität mit Zonenbändern"
                />
                <HrZoneLegend info={info} />
                <p className="dd-chart-note">
                  Ausschnitt aus dem Tagesverlauf (Messpunkte alle 2 Minuten). Zonengrenzen in bpm, nach Herzfrequenzreserve (Ruhepuls Ø 14 Tage:{' '}
                  {fmtNum(info.rhr, 0)} bpm, max. Herzfrequenz: {fmtNum(info.hrMax, 0)} bpm{info.maxEstimated ? ', geschätzt' : ''}) – eigene Annahme.
                </p>
              </>
            )
          }}
        </Loadable>
      </Card>
    </div>
  )
}

/** x-Ticks im Aktivitätsfenster auf runde Minuten (5/10/15/20/30/60). */
function clockTicks(startH: number, endH: number): number[] {
  const startM = startH * 60
  const endM = endH * 60
  const step = [5, 10, 15, 20, 30, 60, 120].find((m) => (endM - startM) / m <= 5) ?? 120
  const out: number[] = []
  for (let m = Math.ceil(startM / step) * step; m <= endM; m += step) out.push(m / 60)
  return out.length >= 2 ? out : [startH, endH]
}

/** Dezimalstunden → "17:30". */
function fmtClock(h: number): string {
  const total = Math.round(h * 60)
  return `${String(Math.floor(total / 60) % 24).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

function ShareCard({ a, dayRow, loading }: { a: ActivityRow; dayRow: DailyMetricsRow | null; loading: boolean }) {
  const share = a.strain_share_pct
  return (
    <Card title="Strain-Anteil am Tag">
      {loading ? (
        <SkeletonCard height={60} />
      ) : (
        <>
          <div className="row-between" style={{ alignItems: 'baseline' }}>
            <span className="xl num" style={{ color: share === null ? 'var(--text-3)' : 'var(--text)' }}>{share !== null ? `${fmtNum(share, 0)} %` : DASH}</span>
            <span className="sm">Tagesstrain {dayRow ? fmtStrain(dayRow.strain) : DASH} · Einheit {fmtStrain(a.strain_activity)}</span>
          </div>
          <div className="dd-meter" role="img" aria-label={`Anteil der Einheit an der Tagesbelastung: ${share !== null ? fmtNum(share, 0) + ' Prozent' : 'keine Angabe'}`}>
            {share !== null ? <div className="dd-meter__fill" style={{ width: `${Math.min(100, Math.max(0, share))}%`, background: 'var(--strain)' }} /> : null}
          </div>
          <div className="dd-meter__scale"><span>0 %</span><span>100 %</span></div>
          <p className="dd-note">Anteil der Belastung (TRIMP) dieser Einheit an der Gesamtbelastung des Tages.</p>
          <div className="dd-actions">
            <Link to={`/strain/${a.date}`} className="btn btn--secondary btn--sm">Strain des Tages ansehen</Link>
          </div>
        </>
      )}
    </Card>
  )
}
