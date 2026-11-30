import type { CSSProperties } from 'react'
import { useSettings } from '../app/SettingsContext.tsx'
import { Card } from '../components/Card.tsx'
import { DateNav } from '../components/DateNav.tsx'
import { Loadable, SkeletonCard } from '../components/EmptyState.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { Ring } from '../components/Ring.tsx'
import { ApproxNote } from '../components/ScoringInfo.tsx'
import { StatTile } from '../components/StatTile.tsx'
import { EventLegend } from '../components/charts/EventMarkers.tsx'
import { LineChart } from '../components/charts/LineChart.tsx'
import { Sparkline } from '../components/charts/Sparkline.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays, daysBetween, diffDays } from '../lib/dates.ts'
import { DASH, fmtInt, fmtNum, fmtSigned } from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import { clamp, dailySeries, mean } from '../lib/stats.ts'
import {
  RECOVERY_BANDS, RECOVERY_ZONE_STATE, RECOVERY_ZONE_TEXT, recoveryColor, recoveryZone,
} from '../lib/zones.ts'
import type { DailyMetricsRow, EventRow, ISODate } from '../types/db.ts'
import { FlagChips, InvalidDate, MissingDay, ScoringInfoButton, useDayRoute } from './dayDetail.tsx'

/** Recovery-Detail (SPEC 6.3): Ring, Zone, Beiträge der Eingänge, 30-Tage-Verlauf, HRV-/Ruhepuls-Verlauf, Body-Battery-Gegencheck. */
export default function Recovery() {
  const data = useData()
  const { settings } = useSettings()
  const { date, today, invalid, setDate } = useDayRoute('recovery')
  const from = addDays(date, -29)
  const range = useAsync(() => data.getDailyRange(from, date), [data, from, date])
  const events = useAsync(() => data.getEvents(from, date), [data, from, date])
  const windowDays = settings?.baseline_window_days ?? 14

  return (
    <div className="stack">
      <PageHeader title="Recovery" back="/" right={<ScoringInfoButton topic="recovery" />} />
      {invalid ? null : <DateNav date={date} onChange={setDate} />}
      {invalid ? (
        <InvalidDate setDate={setDate} />
      ) : (
        <Loadable q={range} skeleton={<><SkeletonCard height={260} /><SkeletonCard height={240} /></>}>
          {(rows) => {
            const row = rows.find((r) => r.date === date)
            if (!row) return <MissingDay date={date} today={today} rows={rows} setDate={setDate} />
            return (
              <div className="stack" style={{ opacity: range.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
                <div className="dd-cols">
                  <div className="dd-col">
                    <div className="dd-o1"><HeroCard row={row} /></div>
                    <div className="dd-o3"><HistoryCard rows={rows} from={from} date={date} events={events.data ?? []} eventsFailed={!!events.error && !events.data} /></div>
                  </div>
                  <div className="dd-col">
                    <div className="dd-o2"><FactorsCard row={row} rows={rows} date={date} windowDays={windowDays} /></div>
                  </div>
                </div>
                <TilesRow row={row} rows={rows} from={from} date={date} windowDays={windowDays} events={events.data ?? []} />
              </div>
            )
          }}
        </Loadable>
      )}
      <ApproxNote topic="recovery" />
    </div>
  )
}

// ---------------------------------------------------------------------------------------------------------------

function HeroCard({ row }: { row: DailyMetricsRow }) {
  const flags = row.data_flags ?? []
  const zone = row.recovery_zone ?? recoveryZone(row.recovery)
  const provisional = flags.includes('baseline_provisional')

  // Zustände ohne Recovery-Wert (SPEC 6.3 / 6.5)
  if (row.recovery === null) {
    const baselineBuilding = flags.includes('baseline_insufficient')
    const awaiting = flags.includes('awaiting_sleep')
    const days = Math.min(4, Math.max(0, row.baseline?.days ?? 0))
    let title = 'Recovery nicht berechenbar'
    let text = 'Für diesen Tag fehlen die nötigen Werte (HRV oder Ruhepuls).'
    if (baselineBuilding) {
      title = `Baseline wird aufgebaut: ${days} von 4 Tagen`
      text = awaiting
        ? 'Recovery erscheint danach. Außerdem fehlen noch die Schlafdaten dieser Nacht.'
        : 'Recovery erscheint danach.'
    } else if (awaiting) {
      title = 'Wartet auf Schlafdaten'
      text = 'Sobald Garmin die Nacht übertragen hat, wird die Recovery beim nächsten Sync berechnet.'
    } else if (flags.includes('no_sleep')) {
      text = 'Für diese Nacht liegen keine Schlafdaten vor.'
    }
    return (
      <section className="card dd-hero" aria-label="Recovery">
        <div className="dd-hero__ring">
          <Ring value={null} max={100} color="var(--text-3)" label="Recovery" ariaLabel="Recovery: keine Angabe" />
        </div>
        <div className="dd-hero__text">
          <p className="dd-hero__state" style={{ color: baselineBuilding ? 'var(--rec-yellow)' : 'var(--text)' }}>{title}</p>
          {baselineBuilding ? (
            <div className="dd-state__steps" role="img" aria-label={`${days} von 4 Tagen Baseline`}>
              {[0, 1, 2, 3].map((i) => <span key={i} className={`dd-state__step${i < days ? ' is-on' : ''}`} />)}
            </div>
          ) : null}
          <p className="dd-hero__lead muted">{text}</p>
          <FlagChips flags={flags} only={['no_hrv', 'no_rhr', 'no_sleep']} />
          <BbCheck row={row} />
        </div>
      </section>
    )
  }

  return (
    <section className="card dd-hero" style={{ ['--glow' as string]: recoveryColor(zone) } as CSSProperties} aria-label="Recovery">
      <div className="dd-hero__ring">
        <Ring
          value={row.recovery} max={100} unit="%" color={recoveryColor(zone)} label="Recovery"
          badge={provisional ? 'vorläufig' : undefined}
        />
      </div>
      <div className="dd-hero__text">
        {zone ? <p className="dd-hero__state" style={{ color: recoveryColor(zone) }}>{RECOVERY_ZONE_STATE[zone]}</p> : null}
        {zone ? <p className="dd-hero__lead">{RECOVERY_ZONE_TEXT[zone]}</p> : null}
        <FlagChips flags={flags} only={['baseline_provisional', 'no_hrv', 'no_rhr']} />
        <BbCheck row={row} />
      </div>
    </section>
  )
}

// ---------------------------------------------------------------------------------------------------------------

/** Gewichte und Untergrenzen der Streuung wie in sync/scoring.py (SPEC 5). */
const W = { hrv: 0.55, rhr: 0.25, resp: 0.05, sleep: 0.15 }
const SD_FLOOR = { hrv: 0.05, rhr: 1.5, resp: 0.3 }

interface Factor {
  key: 'hrv' | 'rhr' | 'resp' | 'sleep'
  name: string
  value: number | null
  digits: number
  unit: string
  baseText: string | null
  /** z-Wert (−3 … +3), positiv = fördert die Recovery. */
  z: number | null
  weight: number
}

function buildFactors(row: DailyMetricsRow, rows: readonly DailyMetricsRow[], date: ISODate, windowDays: number): { factors: Factor[]; c: number | null } {
  const b = row.baseline
  const n = b && b.days > 0 && b.days < windowDays ? b.days : windowDays
  const w = `Ø ${n} Tage`
  const z = (v: number) => clamp(v, -3, 3)

  const hrvOk = row.hrv_ms !== null && row.hrv_ms > 0 && b?.hrv_ln_mean != null && b?.hrv_ln_sd != null
  const rhrOk = row.resting_hr !== null && b?.rhr_mean != null && b?.rhr_sd != null
  const respOk = row.respiration_rate !== null && b?.resp_mean != null && b?.resp_sd != null
  const sleepOk = row.sleep_performance !== null
  // Mittlere Schlafleistung der Baseline-Tage (nur Anzeige; die Formel bewertet gegen 85 %)
  const prior = rows.filter((r) => r.date < date && diffDays(r.date, date) <= windowDays).map((r) => r.sleep_performance)
  const sleepBase = prior.filter((v): v is number => v !== null).length >= 3 ? mean(prior) : null

  const factors: Factor[] = [
    {
      key: 'hrv', name: 'HRV', value: row.hrv_ms, digits: 0, unit: 'ms', weight: W.hrv,
      baseText: b?.hrv_ln_mean != null ? `${w}: ${fmtInt(Math.exp(b.hrv_ln_mean))} ms` : null,
      z: hrvOk ? z((Math.log(row.hrv_ms as number) - (b!.hrv_ln_mean as number)) / Math.max(b!.hrv_ln_sd as number, SD_FLOOR.hrv)) : null,
    },
    {
      key: 'rhr', name: 'Ruhepuls', value: row.resting_hr, digits: 0, unit: 'bpm', weight: W.rhr,
      baseText: b?.rhr_mean != null ? `${w}: ${fmtNum(b.rhr_mean, 0)} bpm` : null,
      z: rhrOk ? z(-((row.resting_hr as number) - (b!.rhr_mean as number)) / Math.max(b!.rhr_sd as number, SD_FLOOR.rhr)) : null,
    },
    {
      key: 'resp', name: 'Atemfrequenz', value: row.respiration_rate, digits: 1, unit: '/min', weight: W.resp,
      baseText: b?.resp_mean != null ? `${w}: ${fmtNum(b.resp_mean, 1)} /min` : null,
      z: respOk ? z(-((row.respiration_rate as number) - (b!.resp_mean as number)) / Math.max(b!.resp_sd as number, SD_FLOOR.resp)) : null,
    },
    {
      key: 'sleep', name: 'Schlafleistung', value: row.sleep_performance, digits: 0, unit: '%', weight: W.sleep,
      baseText: sleepBase !== null ? `${w}: ${fmtNum(sleepBase, 0)} %` : null,
      z: sleepOk ? z(((row.sleep_performance as number) - 85) / 15) : null,
    },
  ]
  const avail = factors.filter((f) => f.z !== null)
  const sumW = avail.reduce((s, f) => s + f.weight, 0)
  const c = sumW > 0 ? avail.reduce((s, f) => s + f.weight * (f.z as number), 0) / sumW : null
  return { factors: factors.map((f) => ({ ...f, weight: f.z !== null && sumW > 0 ? f.weight / sumW : f.weight })), c }
}

function FactorsCard({ row, rows, date, windowDays }: { row: DailyMetricsRow; rows: readonly DailyMetricsRow[]; date: ISODate; windowDays: number }) {
  const { factors, c } = buildFactors(row, rows, date, windowDays)
  return (
    <Card title="Beiträge zur Recovery">
      <p className="sm" style={{ marginBottom: 'var(--sp-4)' }}>
        Abweichung des heutigen Werts von deiner Baseline in Standardabweichungen (z-Wert). Der Mittelstrich ist deine Baseline:
        nach rechts fördert der Wert die Recovery, nach links senkt er sie.
      </p>
      <div className="dd-factors">
        {factors.map((f) => <FactorRow key={f.key} f={f} />)}
      </div>
      {c !== null ? (
        <p className="dd-note">
          Gewichtete Gesamtabweichung: <strong className="num" style={{ color: 'var(--text)' }}>{fmtSigned(c, 1)}</strong> (Schlafleistung
          neutral bei 85 %; fehlende Eingänge werden nicht mitgezählt).
        </p>
      ) : (
        <p className="dd-note">Für diesen Tag liegt keine vollständige Baseline vor.</p>
      )}
    </Card>
  )
}

function FactorRow({ f }: { f: Factor }) {
  const has = f.value !== null
  const z = f.z
  const tone = z === null ? 'var(--text-3)' : z >= 0.25 ? 'var(--rec-green)' : z <= -0.25 ? 'var(--rec-red)' : 'var(--text-2)'
  const effect = z === null ? null : z >= 0.25 ? 'Fördert die Recovery' : z <= -0.25 ? 'Senkt die Recovery' : 'Neutral'
  const fillStyle: CSSProperties | undefined =
    z === null
      ? undefined
      : { left: z >= 0 ? '50%' : `${50 - (Math.abs(z) / 3) * 50}%`, width: `${(Math.abs(z) / 3) * 50}%`, background: tone }
  return (
    <div className="dd-factor">
      <div className="dd-factor__head">
        <span className="dd-factor__name">
          {f.name}
          {z !== null ? <span className="dd-factor__weight">Gewicht {fmtNum(f.weight * 100, 0)} %</span> : null}
        </span>
        {z !== null ? <span className="dd-factor__z num" style={{ color: tone }}>z {fmtSigned(z, 1)}</span> : null}
      </div>
      {has ? (
        <div className="dd-factor__vals">
          <span><strong>{fmtNum(f.value, f.digits)}</strong><span className="dd-factor__unit">{f.unit}</span></span>
          <span>{f.baseText ?? 'Baseline: –'}</span>
        </div>
      ) : (
        <p className="dd-factor__na">{DASH} Heute nicht verfügbar – wird bei der Berechnung ausgelassen.</p>
      )}
      {z !== null ? (
        <>
          <div className="dd-diverge" role="img" aria-label={`${f.name}: z ${fmtSigned(z, 1)}, ${effect}`}>
            <div className="dd-diverge__fill" style={fillStyle} />
          </div>
          <span className="dd-factor__effect" style={{ color: tone }}>{effect}</span>
        </>
      ) : has ? (
        <p className="dd-factor__na">Noch keine Baseline für diesen Wert.</p>
      ) : null}
    </div>
  )
}

// ---------------------------------------------------------------------------------------------------------------

function HistoryCard({ rows, from, date, events, eventsFailed }: { rows: readonly DailyMetricsRow[]; from: ISODate; date: ISODate; events: EventRow[]; eventsFailed: boolean }) {
  const pts = dailySeries(rows, from, date, (r) => r.recovery).map((p) => ({ ...p, color: recoveryColor(p.y) }))
  const has = pts.some((p) => p.y !== null)
  return (
    <Card title="Recovery – 30 Tage">
      {has ? (
        <>
          <LineChart
            data={pts} xDomain={[from, date]} yDomain={[0, 100]} yTicks={[0, 33, 66, 100]} bands={RECOVERY_BANDS} events={events}
            color="var(--text-3)" strokeWidth={1.5} dots label="Recovery" unit=" %" height={210}
            ariaLabel="Recovery der letzten 30 Tage mit Farbzonen und Ereignissen"
          />
          <ul className="event-legend" aria-label="Farbzonen der Recovery">
            <li className="event-legend__item"><span className="dot" style={{ background: 'var(--rec-red)' }} />Rot 1–33</li>
            <li className="event-legend__item"><span className="dot" style={{ background: 'var(--rec-yellow)' }} />Gelb 34–66</li>
            <li className="event-legend__item"><span className="dot" style={{ background: 'var(--rec-green)' }} />Grün 67–99</li>
          </ul>
          {events.length ? <EventLegend types={Array.from(new Set(events.map((e) => e.type)))} /> : null}
          {eventsFailed ? <p className="dd-chart-note">Ereignisse konnten nicht geladen werden.</p> : null}
        </>
      ) : (
        <p className="muted">In den letzten 30 Tagen liegen keine Recovery-Werte vor.</p>
      )}
    </Card>
  )
}

function TilesRow({ row, rows, from, date, windowDays, events }: { row: DailyMetricsRow; rows: readonly DailyMetricsRow[]; from: ISODate; date: ISODate; windowDays: number; events: EventRow[] }) {
  const days = daysBetween(from, date)
  const hrv = dailySeries(rows, from, date, (r) => r.hrv_ms).map((p) => p.y)
  const rhr = dailySeries(rows, from, date, (r) => r.resting_hr).map((p) => p.y)
  const b = row.baseline
  const n = b && b.days > 0 && b.days < windowDays ? b.days : windowDays
  const hrvBand =
    b?.hrv_ln_mean != null && b?.hrv_ln_sd != null
      ? { low: Math.exp(b.hrv_ln_mean - b.hrv_ln_sd), high: Math.exp(b.hrv_ln_mean + b.hrv_ln_sd) }
      : null
  const rhrBand = b?.rhr_mean != null && b?.rhr_sd != null ? { low: b.rhr_mean - b.rhr_sd, high: b.rhr_mean + b.rhr_sd } : null
  return (
    <section>
      <h2 className="label" style={{ margin: '0 0 var(--sp-3) var(--sp-1)' }}>HRV und Ruhepuls – 30 Tage</h2>
      <div className="dd-tiles">
        <StatTile
          label="HRV" value={fmtInt(row.hrv_ms)} unit="ms"
          sub={b?.hrv_ln_mean != null ? `Ø ${n} Tage: ${fmtInt(Math.exp(b.hrv_ln_mean))} ms` : undefined}
        >
          <Sparkline data={hrv} dates={days} height={56} color="var(--rec-green)" band={hrvBand} events={events} unit=" ms" formatY={(v) => fmtNum(v, 0)} ariaLabel="HRV der letzten 30 Tage" />
        </StatTile>
        <StatTile
          label="Ruhepuls" value={fmtInt(row.resting_hr)} unit="bpm"
          sub={b?.rhr_mean != null ? `Ø ${n} Tage: ${fmtNum(b.rhr_mean, 0)} bpm` : undefined}
        >
          <Sparkline data={rhr} dates={days} height={56} color="var(--text-2)" band={rhrBand} events={events} unit=" bpm" formatY={(v) => fmtNum(v, 0)} ariaLabel="Ruhepuls der letzten 30 Tage" />
        </StatTile>
      </div>
      <p className="dd-note">Grau hinterlegt: Baseline des Tages ± 1 Standardabweichung.</p>
    </section>
  )
}

/** Garmin Body Battery als kleiner Gegencheck in der Kopfkarte (fließt nicht in die Recovery ein). */
function BbCheck({ row }: { row: DailyMetricsRow }) {
  const range = row.body_battery_min !== null && row.body_battery_max !== null ? `${row.body_battery_min}–${row.body_battery_max}` : DASH
  return (
    <div className="dd-check">
      <span className="dd-check__title">Gegencheck: Garmin Body Battery</span>
      <div className="dd-check__row">
        <span><strong>{range}</strong>Tagesspanne</span>
        <span><strong>{row.body_battery_charged !== null ? `+${row.body_battery_charged}` : DASH}</strong>aufgeladen</span>
        <span><strong>{row.body_battery_drained !== null ? `−${row.body_battery_drained}` : DASH}</strong>verbraucht</span>
      </div>
    </div>
  )
}
