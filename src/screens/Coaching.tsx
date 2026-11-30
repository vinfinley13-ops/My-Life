import { useState, type KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { useSettings } from '../app/SettingsContext.tsx'
import { ApproxNote } from '../components/ScoringInfo.tsx'
import { Card } from '../components/Card.tsx'
import { Chip, type ChipTone } from '../components/Chip.tsx'
import { ErrorCard, NoDataState, SkeletonCard } from '../components/EmptyState.tsx'
import { Icon } from '../components/Icon.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { Segment } from '../components/Segment.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays, todayISO, weekdayIndex } from '../lib/dates.ts'
import {
  fmtDateLong, fmtDuration, fmtNum, fmtPct, fmtRange, fmtStrain, fmtTimeOfDay, fmtWeekdayLong,
} from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import {
  SLEEP_GOALS, bedtime, efficiencyFromNights, planSleep,
} from '../lib/sleepPlanner.ts'
import {
  RECOVERY_COLOR, RECOVERY_ZONE_LABEL, RECOVERY_ZONE_TEXT, TARGET_STATUS_LABEL, recoveryColor, recoveryZone,
  targetStatus, type TargetStatus,
} from '../lib/zones.ts'
import type { DailyMetricsRow, RecoveryZone, TimeOfDay } from '../types/db.ts'
import './Coaching.css'

type Goal = 70 | 85 | 100
type WakeMode = 'weekday' | 'weekend' | 'custom'

const DEFAULT_WAKE_WEEKDAY: TimeOfDay = '06:30:00'
const DEFAULT_WAKE_WEEKEND: TimeOfDay = '08:30:00'
const DEFAULT_NEED_MIN = 480

/** Beispiel-Recovery je Zone (SPEC 5.5): Rot 20 %, Gelb 50 %, Grün 80 %. Ziel-Mitte = 6 + 0,12 · Recovery, ± 1,5. */
const ZONE_EXAMPLE: Record<RecoveryZone, number> = { red: 20, yellow: 50, green: 80 }
const ZONE_RANGE_TEXT: Record<RecoveryZone, string> = { red: '1–33 %', yellow: '34–66 %', green: '67–99 %' }
const exampleTarget = (rec: number): [number, number] => {
  const mid = 6 + 0.12 * rec
  return [Math.max(0, mid - 1.5), Math.min(21, mid + 1.5)]
}

const STATUS_TONE: Record<TargetStatus, ChipTone> = { below: 'neutral', within: 'ok', above: 'warn' }

const hhmm = (t: TimeOfDay): string => fmtTimeOfDay(t)
const pctOf = (v: number): string => `${Math.min(100, Math.max(0, (v / 21) * 100))}%`

/** Coaching (SPEC 6.3): Strain-Ziel für heute und Schlafplaner mit Bettzeit-Empfehlung. */
export default function Coaching() {
  const data = useData()
  const { settings, loading: settingsLoading } = useSettings()
  const today = todayISO()
  const q = useAsync(() => data.getDailyRange(addDays(today, -29), today), [data, today])
  const rows = q.data
  const row = rows?.find((r) => r.date === today) ?? null

  return (
    <div className="stack">
      <PageHeader title="Coaching" subtitle={`Heute · ${fmtDateLong(today)}`} />
      {q.error && !rows ? (
        <ErrorCard error={q.error} onRetry={q.reload} />
      ) : !rows ? (
        <>
          <SkeletonCard height={240} />
          <SkeletonCard height={320} />
        </>
      ) : (
        <div className="coaching__cols" style={{ opacity: q.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
          <div className="coaching__col">
            {rows.length === 0 ? <NoDataState /> : <TargetCard row={row} rows={rows} />}
            <ZoneCard row={row} />
          </div>
          <div className="coaching__col">
            {settingsLoading && !settings ? <SkeletonCard height={420} /> : <Planner rows={rows} row={row} today={today} />}
          </div>
        </div>
      )}
      <ApproxNote topic="strain" />
    </div>
  )
}

// ---------- Strain-Ziel ----------

function TargetCard({ row, rows }: { row: DailyMetricsRow | null; rows: DailyMetricsRow[] }) {
  if (!row) {
    const latest = rows[rows.length - 1]
    return (
      <Card title="Strain-Ziel heute">
        <p className="muted">Für heute liegen noch keine Daten vor. Der Sync läuft mehrmals täglich.</p>
        {latest ? <p className="sm" style={{ marginTop: 'var(--sp-2)' }}>Letzter Stand: {fmtDateLong(latest.date)}.</p> : null}
      </Card>
    )
  }
  const low = row.strain_target_low
  const high = row.strain_target_high
  if (low === null || high === null) {
    const flags = row.data_flags ?? []
    const days = row.baseline?.days ?? 0
    return (
      <Card title="Strain-Ziel heute">
        <p className="muted">
          {flags.includes('baseline_insufficient')
            ? `Baseline wird aufgebaut (${days}/4 Tage). Das Strain-Ziel erscheint danach.`
            : 'Das Strain-Ziel erscheint, sobald eine Recovery vorliegt.'}
        </p>
        {flags.includes('awaiting_sleep') ? <p className="sm" style={{ marginTop: 'var(--sp-2)' }}>Wartet auf Schlafdaten.</p> : null}
      </Card>
    )
  }
  const zone = row.recovery_zone ?? recoveryZone(row.recovery)
  const status = targetStatus(row.strain, low, high)
  const strain = row.strain
  let statusText: string
  if (strain === null) statusText = 'Noch kein Strain für heute gemessen.'
  else if (status === 'below') statusText = `Noch ${fmtNum(low - strain, 1)} Strain bis zum Zielbereich.`
  else if (status === 'within') statusText = 'Du liegst im Zielbereich – das passt zu deiner Recovery.'
  else statusText = `${fmtNum(strain - high, 1)} über dem Zielbereich – heute eher ruhig ausklingen lassen und auf guten Schlaf achten.`
  return (
    <Card title="Strain-Ziel heute" action={status ? <Chip tone={STATUS_TONE[status]}>{TARGET_STATUS_LABEL[status]}</Chip> : null}>
      <div className="coaching__target">
        <div>
          <div className="hero num" data-testid="target-range">{fmtRange(low, high, 1)}</div>
          <div className="sm">Zielkorridor (Strain 0–21)</div>
        </div>
        {row.recovery !== null && zone ? (
          <div className="coaching__rec">
            <span className="dot" style={{ background: recoveryColor(zone) }} aria-hidden="true" />
            <span>Recovery <strong className="num">{fmtPct(row.recovery)}</strong></span>
          </div>
        ) : null}
      </div>
      <div className="coaching__meter" role="img" aria-label={`Strain ${fmtStrain(strain)} von 21, Zielkorridor ${fmtRange(low, high, 1)}`}>
        <div className="coaching__corridor" style={{ left: pctOf(low), width: `calc(${pctOf(high)} - ${pctOf(low)})` }} />
        {strain !== null ? <div className="coaching__fill" style={{ width: pctOf(strain) }} /> : null}
      </div>
      <div className="coaching__scale" aria-hidden="true"><span>0</span><span>7</span><span>14</span><span>21</span></div>
      <div className="coaching__now">
        <div>
          <div className="label">Aktueller Strain</div>
          <div className="xl num">{fmtStrain(strain)}</div>
        </div>
        <p className="coaching__status">{statusText}</p>
      </div>
      {zone ? <p className="coaching__zonetext" style={{ borderColor: recoveryColor(zone) }}>{RECOVERY_ZONE_TEXT[zone]}</p> : null}
      {row.recovery === null && zone === null ? (
        <p className="sm" style={{ marginTop: 'var(--sp-3)' }}>
          Recovery wartet auf Schlafdaten – das Ziel stützt sich auf die letzte bekannte Recovery.
        </p>
      ) : null}
    </Card>
  )
}

function ZoneCard({ row }: { row: DailyMetricsRow | null }) {
  const current: RecoveryZone | null = row ? (row.recovery_zone ?? recoveryZone(row.recovery)) : null
  const zones: RecoveryZone[] = ['green', 'yellow', 'red']
  return (
    <Card title="Ziel je Recovery-Zone">
      <ul className="coaching__zones">
        {zones.map((z) => {
          const [lo, hi] = exampleTarget(ZONE_EXAMPLE[z])
          return (
            <li key={z} className={`coaching__zone${current === z ? ' is-current' : ''}`} aria-current={current === z ? 'true' : undefined}>
              <span className="coaching__zonebar" style={{ background: RECOVERY_COLOR[z] }} aria-hidden="true" />
              <div className="coaching__zonebody">
                <div className="coaching__zonehead">
                  <strong>{RECOVERY_ZONE_LABEL[z]}</strong>
                  <span className="sm num">Recovery {ZONE_RANGE_TEXT[z]}</span>
                  {current === z ? <Chip tone="info">Heute</Chip> : null}
                </div>
                <p className="muted sm">{RECOVERY_ZONE_TEXT[z].replace(/^[^:]+:\s*/, '')}</p>
                <p className="sm">Beispiel: bei {ZONE_EXAMPLE[z]} % Recovery liegt das Ziel bei <strong className="num">{fmtRange(lo, hi, 1)}</strong>.</p>
              </div>
            </li>
          )
        })}
      </ul>
      <p className="xs" style={{ marginTop: 'var(--sp-3)' }}>
        Berechnung (eigene Annahme): Ziel-Mitte = 6 + 0,12 × Recovery, Korridor ± 1,5 Strain.
      </p>
    </Card>
  )
}

// ---------- Schlafplaner ----------

function Planner({ rows, row, today }: { rows: DailyMetricsRow[]; row: DailyMetricsRow | null; today: string }) {
  const { settings } = useSettings()
  const wakeDate = addDays(today, 1)
  const wd = settings?.wake_time_weekday ?? DEFAULT_WAKE_WEEKDAY
  const we = settings?.wake_time_weekend ?? DEFAULT_WAKE_WEEKEND
  const autoMode: WakeMode = weekdayIndex(wakeDate) < 5 ? 'weekday' : 'weekend'

  // Lokale Eingaben (werden nicht gespeichert): Weckzeit-Modus, eigene Weckzeit, Ziel
  const [mode, setMode] = useState<WakeMode | null>(null)
  const [customTime, setCustomTime] = useState('06:30')
  const [goalSel, setGoalSel] = useState<Goal | null>(null)

  const effMode: WakeMode = mode ?? autoMode
  const wake: TimeOfDay = effMode === 'custom' ? `${customTime}:00` : effMode === 'weekday' ? wd : we
  const goal: Goal = goalSel ?? settings?.sleep_goal_pct ?? 100

  const tonight = row?.sleep_need_tonight_min ?? null
  const base = settings?.base_sleep_need_min ?? DEFAULT_NEED_MIN
  const need = tonight ?? base
  const effs = rows.map((r) => r.sleep_efficiency)
  const hasEff = effs.some((e) => e !== null)
  const eff = efficiencyFromNights(effs)
  const plan = planSleep(wake, need, goal, eff)
  const debt = row?.sleep_debt_min ?? null

  const chooseMode = (m: WakeMode) => {
    if (m === 'custom') setCustomTime(hhmm(wake))
    setMode(m)
  }
  const onGoalKey = (e: KeyboardEvent, idx: number) => {
    const n = SLEEP_GOALS.length
    let next = -1
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = (idx + 1) % n
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = (idx - 1 + n) % n
    if (next >= 0) {
      e.preventDefault()
      setGoalSel(SLEEP_GOALS[next].pct)
      const el = (e.currentTarget.parentElement?.children[next] as HTMLElement | undefined)
      el?.focus()
    }
  }

  return (
    <Card title="Schlafplaner">
      <div className="field">
        <label className="field__label" htmlFor="planner-wake">Weckzeit morgen ({fmtWeekdayLong(wakeDate)})</label>
        <input
          id="planner-wake" className="input" type="time" value={hhmm(wake)}
          onChange={(e) => { if (e.target.value) { setCustomTime(e.target.value); setMode('custom') } }}
        />
        <Segment<WakeMode>
          ariaLabel="Weckzeit-Voreinstellung" value={effMode} onChange={chooseMode}
          options={[
            { value: 'weekday', label: 'Werktag', ariaLabel: `Werktag, ${hhmm(wd)} Uhr` },
            { value: 'weekend', label: 'Wochenende', ariaLabel: `Wochenende, ${hhmm(we)} Uhr` },
            { value: 'custom', label: 'Eigene', ariaLabel: 'Eigene Weckzeit' },
          ]}
        />
        <span className="field__hint">
          Aus den Einstellungen: Werktag (Mo–Fr) {hhmm(wd)}, Wochenende {hhmm(we)}. Eigene Zeiten gelten nur hier und werden nicht gespeichert.
        </span>
      </div>

      <div className="field" style={{ marginTop: 'var(--sp-4)' }}>
        <span className="field__label" id="planner-goal-label">Schlafziel</span>
        <div className="coaching__goals" role="radiogroup" aria-labelledby="planner-goal-label">
          {SLEEP_GOALS.map((g, i) => {
            const on = g.pct === goal
            return (
              <button
                key={g.pct} type="button" role="radio" aria-checked={on} tabIndex={on ? 0 : -1}
                className={`coaching__goal${on ? ' is-on' : ''}`} onClick={() => setGoalSel(g.pct)} onKeyDown={(e) => onGoalKey(e, i)}
                aria-label={`${g.pct} Prozent, ${g.label}, Bettzeit ${bedtime(wake, need, g.pct, eff)}`}
              >
                <span className="coaching__goal-pct num">{g.pct} %</span>
                <span className="coaching__goal-name">{g.label}</span>
                <span className="coaching__goal-bed num">{bedtime(wake, need, g.pct, eff)}</span>
              </button>
            )
          })}
        </div>
      </div>

      <div className="coaching__result" aria-live="polite">
        <div className="label">Empfohlene Bettzeit</div>
        <div className="hero num coaching__bedtime" data-testid="bedtime">{plan.bedtime}</div>
        <p className="sm">
          Aufwachen {hhmm(wake)} · {fmtDuration(plan.timeInBedMin)} im Bett · {fmtDuration(plan.targetSleepMin)} Schlaf ({goal} % des Bedarfs)
        </p>
      </div>

      <div className="coaching__facts">
        <div className="coaching__fact">
          <div className="coaching__fact-text">
            <div className="label">Bedarf heute Nacht</div>
            <div className="sm">
              {tonight === null ? 'Grundbedarf – die Berechnung für heute Nacht liegt noch nicht vor.' : 'Grundbedarf + Belastung + Schlafschuld − Nickerchen'}
            </div>
          </div>
          <div className="xl num" data-testid="need-tonight">{fmtDuration(need)}</div>
        </div>
        <div className="coaching__fact">
          <div className="coaching__fact-text">
            <div className="label">Schlafschuld</div>
            <div className="sm">{debt === null ? 'Noch nicht berechnet.' : 'aus den letzten Nächten, höchstens 1:30 h'}</div>
          </div>
          <div className="xl num" data-testid="sleep-debt">{fmtDuration(debt)}</div>
        </div>
      </div>

      <p className="xs" style={{ marginTop: 'var(--sp-3)' }}>
        Rechnung: Zeit im Bett = Bedarf × Ziel ÷ Effizienz ({hasEff ? `Ø ${fmtPct(eff * 100)} der letzten 14 Nächte` : `Standard ${fmtPct(eff * 100)}`}); Bettzeit auf 5 Minuten abgerundet.
      </p>
      <div style={{ marginTop: 'var(--sp-4)' }}>
        <Link to="/settings" className="btn btn--secondary btn--sm btn--block">
          <Icon name="settings" size={18} /> Weckzeiten in Einstellungen ändern
        </Link>
      </div>
    </Card>
  )
}
