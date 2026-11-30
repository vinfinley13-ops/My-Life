import { useState, type CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { useSettings } from '../app/SettingsContext.tsx'
import { ApproxNote } from '../components/ScoringInfo.tsx'
import { Card } from '../components/Card.tsx'
import { Chip } from '../components/Chip.tsx'
import { DateNav } from '../components/DateNav.tsx'
import { NoDataState, SkeletonCard, ErrorCard } from '../components/EmptyState.tsx'
import { EventTypeIcon, Icon } from '../components/Icon.tsx'
import { Ring } from '../components/Ring.tsx'
import { StatTile } from '../components/StatTile.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays, diffDays, todayISO } from '../lib/dates.ts'
import { EVENT_TYPE_COLOR, eventRelativeText } from '../lib/eventTypes.ts'
import {
  DASH, fmtDistance, fmtDuration, fmtInt, fmtNum, fmtRange, fmtStrain, fmtTimeOfDay, fmtWeekdayShort,
} from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import {
  RECOVERY_ZONE_STATE, RECOVERY_ZONE_TEXT, TARGET_STATUS_LABEL, recoveryColor, recoveryZone, stressColor,
  stressLevelLabel, strainZoneLabel, targetStatus,
} from '../lib/zones.ts'
import type { DailyMetricsRow, EventRow, ISODate } from '../types/db.ts'

/** Heute/Home (SPEC 6.3): drei Ringe, Gegencheck, Tageszusammenfassung, Coaching, Hinweise, Wochenstreifen. */
export default function Home() {
  const data = useData()
  const { settings } = useSettings()
  const today = todayISO()
  const [date, setDate] = useState<ISODate>(today)

  const range = useAsync(() => data.getDailyRange(addDays(date, -30), date), [data, date])
  const events = useAsync(() => data.getEvents(addDays(date, -3), addDays(date, 3)), [data, date])

  const rows = range.data
  const row = rows?.find((r) => r.date === date) ?? null
  const hasAnyData = !!rows && rows.length > 0

  return (
    <div className="home">
      <DateNav date={date} onChange={setDate} />
      {range.error && !rows ? (
        <ErrorCard error={range.error} onRetry={range.reload} />
      ) : !rows ? (
        <>
          <SkeletonCard height={260} />
          <SkeletonCard height={200} />
        </>
      ) : !hasAnyData ? (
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
        <div className="home__cols" style={{ opacity: range.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
          <div className="home__col">
            <RingsCard row={row} date={date} today={today} />
            <Summary row={row} date={date} windowDays={settings?.baseline_window_days ?? 14} />
          </div>
          <div className="home__col">
            <CoachingCard row={row} />
            <HintsCard row={row} events={events.data ?? []} date={date} />
            <WeekCard rows={rows} date={date} onSelect={setDate} />
          </div>
        </div>
      )}
      <ApproxNote />
    </div>
  )
}

const dateSuffix = (date: ISODate, today: ISODate): string => (date === today ? '' : `/${date}`)

function RingsCard({ row, date, today }: { row: DailyMetricsRow; date: ISODate; today: ISODate }) {
  const sfx = dateSuffix(date, today)
  const recZone = row.recovery_zone ?? recoveryZone(row.recovery)
  const flags = row.data_flags ?? []
  const provisional = flags.includes('baseline_provisional')
  const strainTarget: [number, number] | null =
    row.strain_target_low !== null && row.strain_target_high !== null ? [row.strain_target_low, row.strain_target_high] : null

  let note: string | null = null
  if (row.recovery === null) {
    if (flags.includes('awaiting_sleep')) note = 'Wartet auf Schlafdaten.'
    else if (flags.includes('baseline_insufficient')) note = `Baseline wird aufgebaut (${row.baseline?.days ?? 0}/4 Tage). Recovery erscheint danach.`
    else if (flags.includes('no_sleep')) note = 'Keine Schlafdaten für diese Nacht.'
  }
  const garmin = row.garmin_sleep_score !== null ? `Garmin ${row.garmin_sleep_score}` : DASH
  const bb =
    row.body_battery_min !== null && row.body_battery_max !== null ? `BB ${row.body_battery_min}–${row.body_battery_max}` : DASH
  const target = strainTarget ? `Ziel ${fmtRange(strainTarget[0], strainTarget[1], 1)}` : DASH

  return (
    <section className="card rings-card" style={{ ['--glow' as string]: recoveryColor(recZone) } as CSSProperties} aria-label="Schlaf, Recovery und Strain">
      <div className="rings">
        <Link to={`/sleep${sfx}`} className="rings__col" aria-label="Schlaf-Details">
          <Ring
            value={row.sleep_performance} max={100} color="var(--sleep)" unit="%" label="Schlaf"
            sub={row.sleep_asleep_min !== null ? fmtDuration(row.sleep_asleep_min) : undefined}
          />
          <span className="rings__check num" title="Garmin-Schlafscore (Gegencheck)">{garmin}</span>
        </Link>
        <Link to={`/recovery${sfx}`} className="rings__col" aria-label="Recovery-Details">
          <Ring
            value={row.recovery} max={100} color={recoveryColor(recZone)} unit="%" label="Recovery"
            sub={recZone ? RECOVERY_ZONE_STATE[recZone] : undefined} badge={provisional && row.recovery !== null ? 'vorläufig' : undefined}
          />
          <span className="rings__check num" title="Garmin Body Battery (Gegencheck)">{bb}</span>
        </Link>
        <Link to={`/strain${sfx}`} className="rings__col" aria-label="Strain-Details">
          <Ring
            value={row.strain} max={21} color="var(--strain)" display={fmtStrain(row.strain)} label="Strain"
            sub={row.strain !== null ? strainZoneLabel(row.strain) : undefined} target={strainTarget}
          />
          <span className="rings__check num" title="Strain-Zielkorridor">{target}</span>
        </Link>
      </div>
      {note ? <p className="rings__note">{note}</p> : null}
    </section>
  )
}

function Summary({ row, date, windowDays }: { row: DailyMetricsRow; date: ISODate; windowDays: number }) {
  const b = row.baseline
  const hrvBase = b?.hrv_ln_mean !== null && b?.hrv_ln_mean !== undefined ? Math.exp(b.hrv_ln_mean) : null
  const w = `Ø ${windowDays} Tage`
  const sfx = dateSuffix(date, todayISO())
  return (
    <section>
      <h2 className="label" style={{ margin: '0 0 var(--sp-3) var(--sp-1)' }}>Tageszusammenfassung</h2>
      <div className="home-tiles">
        <StatTile label="HRV" value={fmtInt(row.hrv_ms)} unit="ms" sub={hrvBase !== null ? `${w}: ${fmtInt(hrvBase)} ms` : undefined} to={`/recovery${sfx}`} />
        <StatTile label="Ruhepuls" value={fmtInt(row.resting_hr)} unit="bpm" sub={b?.rhr_mean ? `${w}: ${fmtInt(b.rhr_mean)} bpm` : undefined} to={`/recovery${sfx}`} />
        <StatTile label="Atemfrequenz" value={fmtNum(row.respiration_rate, 1)} unit="/min" sub={b?.resp_mean ? `${w}: ${fmtNum(b.resp_mean, 1)}` : undefined} to={`/recovery${sfx}`} />
        <StatTile
          label="Schlafdauer" value={fmtDuration(row.sleep_asleep_min)}
          sub={row.sleep_need_min !== null ? `Bedarf ${fmtDuration(row.sleep_need_min)}` : undefined} to={`/sleep${sfx}`}
        />
        <StatTile label="Schritte" value={fmtInt(row.steps)} sub={row.distance_m !== null ? fmtDistance(row.distance_m) : undefined} />
        <StatTile
          label="Stress" value={fmtNum(row.stress_score, 1)} unit="/ 3" color={stressColor(row.stress_score)}
          sub={row.stress_score !== null ? `${stressLevelLabel(row.stress_score)}${row.stress_high_min ? ` · ${row.stress_high_min} min hoch` : ''}` : undefined}
          to="/health"
        />
      </div>
    </section>
  )
}

function CoachingCard({ row }: { row: DailyMetricsRow }) {
  const low = row.strain_target_low
  const high = row.strain_target_high
  const zone = row.recovery_zone ?? recoveryZone(row.recovery)
  const status = targetStatus(row.strain, low, high)
  const pct = (v: number) => `${Math.min(100, Math.max(0, (v / 21) * 100))}%`
  const statusColor = status === 'within' ? 'var(--ok)' : status === 'above' ? 'var(--warn)' : 'var(--text-2)'
  return (
    <Card title="Coaching" action={<Link to="/coaching" className="btn btn--link btn--sm" style={{ margin: '-10px -8px' }}>Details</Link>}>
      {low !== null && high !== null ? (
        <>
          <div className="coach__target">
            <span className="xl num">{fmtRange(low, high, 1)}</span>
            <span className="sm">Strain-Ziel</span>
          </div>
          <div className="meter" role="img" aria-label={`Strain ${fmtStrain(row.strain)} von 21, Ziel ${fmtRange(low, high, 1)}`}>
            <div className="meter__corridor" style={{ left: pct(low), width: `calc(${pct(high)} - ${pct(low)})` }} />
            {row.strain !== null ? <div className="meter__fill" style={{ width: pct(row.strain) }} /> : null}
          </div>
          <div className="meter__scale"><span>0</span><span>7</span><span>14</span><span>21</span></div>
          <p className="sm" style={{ marginTop: 'var(--sp-3)' }}>
            Aktuell <strong className="num" style={{ color: 'var(--text)' }}>{fmtStrain(row.strain)}</strong>
            {status ? <> · <span className="coach__status" style={{ color: statusColor }}>{TARGET_STATUS_LABEL[status]}</span></> : null}
          </p>
        </>
      ) : (
        <p className="muted">Strain-Ziel erscheint, sobald eine Recovery vorliegt.</p>
      )}
      {zone ? <p className="coach__text">{RECOVERY_ZONE_TEXT[zone]}</p> : null}
      {row.recommended_bedtime ? (
        <div className="coach__bed">
          <Icon name="bed" />
          <span>Empfohlene Bettzeit <strong>{fmtTimeOfDay(row.recommended_bedtime)}</strong></span>
        </div>
      ) : null}
    </Card>
  )
}

function HintsCard({ row, events, date }: { row: DailyMetricsRow; events: EventRow[]; date: ISODate }) {
  const flagged = (row.health_flags ?? []).filter((f) => f.status === 'warn' || f.status === 'alert')
  const worst = flagged.some((f) => f.status === 'alert')
  let health: { tone: 'ok' | 'warn' | 'alert' | 'neutral'; text: string; icon: 'check' | 'alert' | 'info' }
  if (row.health_status === 'ok') health = { tone: 'ok', text: 'Alle Werte unauffällig', icon: 'check' }
  else if (row.health_status === 'warn' || row.health_status === 'alert') {
    health = { tone: worst ? 'alert' : 'warn', text: flagged.length === 1 ? '1 Wert auffällig' : `${flagged.length} Werte auffällig`, icon: 'alert' }
  } else health = { tone: 'neutral', text: 'Health-Monitor: noch zu wenig Daten', icon: 'info' }
  const sorted = [...events].sort((a, b) => Math.abs(diffDays(date, a.start_date)) - Math.abs(diffDays(date, b.start_date)))
  return (
    <Card title="Hinweise">
      <div className="chip-row">
        <Chip to="/health" tone={health.tone} icon={<Icon name={health.icon} />}>{health.text}</Chip>
        {sorted.map((e) => (
          <Chip key={e.id} to="/events" color={EVENT_TYPE_COLOR[e.type]} icon={<EventTypeIcon type={e.type} size={16} />}>
            {e.label} – {eventRelativeText(e, date)}
          </Chip>
        ))}
      </div>
    </Card>
  )
}

function WeekCard({ rows, date, onSelect }: { rows: DailyMetricsRow[]; date: ISODate; onSelect: (d: ISODate) => void }) {
  const days = Array.from({ length: 7 }, (_, i) => addDays(date, i - 6))
  const byDate = new Map(rows.map((r) => [r.date, r]))
  return (
    <Card title="Letzte 7 Tage">
      <div className="week">
        {days.map((d) => {
          const r = byDate.get(d)
          const rec = r?.recovery ?? null
          const st = r?.strain ?? null
          return (
            <button
              key={d} type="button" className={`week__day${d === date ? ' is-sel' : ''}`} onClick={() => onSelect(d)}
              aria-label={`${fmtWeekdayShort(d)}: Recovery ${rec ?? 'keine Angabe'}, Strain ${st === null ? 'keine Angabe' : fmtStrain(st)}`}
              aria-pressed={d === date}
            >
              <span className="week__bars">
                <span className="week__bar" style={{ height: rec === null ? 3 : `${Math.max(5, rec * 0.64)}px`, background: rec === null ? undefined : recoveryColor(rec) }} />
                <span className="week__bar" style={{ height: st === null ? 3 : `${Math.max(5, (st / 21) * 64)}px`, background: st === null ? undefined : 'var(--strain)' }} />
              </span>
              <span className="week__label">{fmtWeekdayShort(d)}</span>
            </button>
          )
        })}
      </div>
      <div className="week__legend">
        <span><span className="dot" style={{ background: 'var(--rec-green)' }} />Recovery</span>
        <span><span className="dot" style={{ background: 'var(--strain)' }} />Strain</span>
      </div>
    </Card>
  )
}
