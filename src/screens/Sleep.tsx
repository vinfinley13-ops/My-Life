import type { CSSProperties } from 'react'
import { useSettings } from '../app/SettingsContext.tsx'
import { Card } from '../components/Card.tsx'
import { DateNav } from '../components/DateNav.tsx'
import { Loadable, SkeletonCard } from '../components/EmptyState.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { Ring } from '../components/Ring.tsx'
import { ApproxNote } from '../components/ScoringInfo.tsx'
import { StatTile } from '../components/StatTile.tsx'
import { BarChart } from '../components/charts/BarChart.tsx'
import { EventLegend } from '../components/charts/EventMarkers.tsx'
import { StackedBar, type StackSegment } from '../components/charts/StackedBar.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays } from '../lib/dates.ts'
import { DASH, fmtDuration, fmtInt, fmtNum, fmtStrain, fmtTime, fmtTimeOfDay } from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import { dailySeries } from '../lib/stats.ts'
import { SLEEP_COLOR, SLEEP_STAGE_COLOR, SLEEP_STAGE_LABEL } from '../lib/zones.ts'
import type { DailyMetricsRow, EventRow, ISODate, SettingsRow } from '../types/db.ts'
import { FlagChips, InvalidDate, MissingDay, ScoringInfoButton, hm, signedMin, useDayRoute } from './dayDetail.tsx'

/** Schlaf-Detail (SPEC 6.3): Ring Schlafleistung, geschlafen vs. Bedarf, Bedarf-Aufschlüsselung, Phasen, erholsamer Schlaf, Kennzahlen, 14 Nächte. */
export default function Sleep() {
  const data = useData()
  const { settings } = useSettings()
  const { date, today, invalid, setDate } = useDayRoute('sleep')
  // 15 Tage: der Vortag wird für den Belastungszuschlag und das Nickerchen gebraucht, 14 Nächte für das Diagramm
  const from = addDays(date, -14)
  const range = useAsync(() => data.getDailyRange(from, date), [data, from, date])
  const eventsQ = useAsync(() => data.getEvents(addDays(date, -13), date), [data, date])

  return (
    <div className="stack">
      <PageHeader title="Schlaf" back="/" right={<ScoringInfoButton topic="sleep" />} />
      {invalid ? null : <DateNav date={date} onChange={setDate} />}
      {invalid ? (
        <InvalidDate setDate={setDate} />
      ) : (
        <Loadable q={range} skeleton={<><SkeletonCard height={260} /><SkeletonCard height={240} /></>}>
          {(rows) => {
            const row = rows.find((r) => r.date === date)
            if (!row) return <MissingDay date={date} today={today} rows={rows} setDate={setDate} />
            const hasSleep = row.sleep_asleep_min !== null
            return (
              <div className="stack" style={{ opacity: range.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
                {hasSleep ? (
                  <>
                    <div className="dd-cols">
                      <div className="dd-col">
                        <div className="dd-o1"><HeroCard row={row} hasSleep /></div>
                        <div className="dd-o3"><StagesCard row={row} /></div>
                      </div>
                      <div className="dd-col">
                        <div className="dd-o2"><NeedCard row={row} rows={rows} date={date} settings={settings} /></div>
                        <div className="dd-o4"><RestorativeCard row={row} /></div>
                      </div>
                    </div>
                    <TilesCard row={row} />
                  </>
                ) : (
                  <HeroCard row={row} hasSleep={false} />
                )}
                <HistoryCard rows={rows} from={addDays(date, -13)} date={date} events={eventsQ.data ?? []} />
              </div>
            )
          }}
        </Loadable>
      )}
      <ApproxNote topic="sleep" />
    </div>
  )
}

// ---------------------------------------------------------------------------------------------------------------

function HeroCard({ row, hasSleep }: { row: DailyMetricsRow; hasSleep: boolean }) {
  const flags = row.data_flags ?? []
  if (!hasSleep) {
    const awaiting = flags.includes('awaiting_sleep')
    return (
      <section className="card dd-hero" aria-label="Schlafleistung">
        <div className="dd-hero__ring">
          <Ring value={null} max={100} color={SLEEP_COLOR} label="Schlafleistung" ariaLabel="Schlafleistung: keine Angabe" />
        </div>
        <div className="dd-hero__text">
          <p className="dd-hero__state">{awaiting ? 'Wartet auf Schlafdaten' : 'Keine Schlafdaten'}</p>
          <p className="dd-hero__lead muted">
            {awaiting
              ? 'Sobald Garmin die Nacht übertragen hat, wird der Schlaf beim nächsten Sync berechnet.'
              : 'Für diese Nacht liegen keine Schlafdaten vor.'}
          </p>
        </div>
      </section>
    )
  }
  return (
    <section className="card dd-hero" style={{ ['--glow' as string]: SLEEP_COLOR } as CSSProperties} aria-label="Schlafleistung">
      <div className="dd-hero__ring">
        <Ring value={row.sleep_performance} max={100} unit="%" color={SLEEP_COLOR} label="Schlafleistung" />
      </div>
      <div className="dd-hero__text">
        <p className="dd-hero__state num" style={{ color: SLEEP_COLOR }}>
          {hm(row.sleep_asleep_min)} von {fmtDuration(row.sleep_need_min)}
        </p>
        <p className="dd-hero__lead">Geschlafen im Verhältnis zu deinem Schlafbedarf für diese Nacht.</p>
        <p className="sm">
          Bettzeit <strong className="num" style={{ color: 'var(--text)' }}>{fmtTime(row.sleep_start)}</strong> · Aufgewacht{' '}
          <strong className="num" style={{ color: 'var(--text)' }}>{fmtTime(row.sleep_end)}</strong>
        </p>
        <p className="xs">Garmin-Schlafscore (Gegencheck): {row.garmin_sleep_score !== null ? fmtInt(row.garmin_sleep_score) : DASH}</p>
        <FlagChips flags={flags} only={['sleep_stages_missing']} />
      </div>
    </section>
  )
}

// ---------------------------------------------------------------------------------------------------------------

function NeedCard({ row, rows, date, settings }: { row: DailyMetricsRow; rows: readonly DailyMetricsRow[]; date: ISODate; settings: SettingsRow | null }) {
  const prev = rows.find((r) => r.date === addDays(date, -1))
  const need = row.sleep_need_min
  const strainPrev = prev?.strain ?? null
  const add = strainPrev !== null ? Math.min(45, Math.max(0, (strainPrev - 10) * 4)) : 0
  const debt = row.sleep_debt_min ?? 0
  const nap = prev?.nap_min != null ? Math.min(60, prev.nap_min) : 0
  const base = settings?.base_sleep_need_min ?? (need !== null ? need - add - debt + nap : null)
  const residual = need !== null && base !== null ? need - (base + add + debt - nap) : 0
  return (
    <Card title="Schlafbedarf">
      {need === null || base === null ? (
        <p className="muted">Für diese Nacht liegt kein berechneter Schlafbedarf vor.</p>
      ) : (
        <>
          <div className="dd-kv">
            <div className="dd-kv__row"><span className="dd-kv__key">Grundbedarf</span><span className="dd-kv__val">{fmtDuration(base)}</span></div>
            <div className="dd-kv__row">
              <span className="dd-kv__key">+ Belastung{strainPrev !== null ? ` (Strain gestern ${fmtStrain(strainPrev)})` : ' (Strain gestern unbekannt)'}</span>
              <span className="dd-kv__val">{signedMin(add)}</span>
            </div>
            <div className="dd-kv__row"><span className="dd-kv__key">+ Schlafschuld (letzte 3 Nächte)</span><span className="dd-kv__val">{signedMin(debt)}</span></div>
            <div className="dd-kv__row">
              <span className="dd-kv__key">− Nickerchen (gestern)</span>
              <span className="dd-kv__val">{nap > 0 ? signedMin(-nap) : '0 min'}</span>
            </div>
            {Math.abs(residual) > 2 ? (
              <div className="dd-kv__row"><span className="dd-kv__key">Anpassung (Einstellungen seit der Berechnung geändert)</span><span className="dd-kv__val">{signedMin(residual)}</span></div>
            ) : null}
            <div className="dd-kv__row dd-kv__row--total"><span className="dd-kv__key">= Schlafbedarf</span><span className="dd-kv__val">{fmtDuration(need)}</span></div>
            <div className="dd-kv__row"><span className="dd-kv__key">Geschlafen</span><span className="dd-kv__val">{fmtDuration(row.sleep_asleep_min)}</span></div>
            <div className="dd-kv__row dd-kv__row--total"><span className="dd-kv__key">Schlafleistung</span><span className="dd-kv__val" style={{ color: SLEEP_COLOR }}>{row.sleep_performance !== null ? `${fmtNum(row.sleep_performance, 0)} %` : DASH}</span></div>
          </div>
          {row.sleep_need_tonight_min !== null ? (
            <p className="dd-note">
              Für die kommende Nacht: Bedarf {fmtDuration(row.sleep_need_tonight_min)}
              {row.recommended_bedtime ? `, empfohlene Bettzeit ${fmtTimeOfDay(row.recommended_bedtime)}` : ''}.
            </p>
          ) : null}
        </>
      )}
    </Card>
  )
}

function StagesCard({ row }: { row: DailyMetricsRow }) {
  const flags = row.data_flags ?? []
  const stages: Array<[keyof typeof SLEEP_STAGE_LABEL, number | null]> = [
    ['awake', row.sleep_awake_min],
    ['light', row.sleep_light_min],
    ['deep', row.sleep_deep_min],
    ['rem', row.sleep_rem_min],
  ]
  const missing = flags.includes('sleep_stages_missing') || stages.some(([, v]) => v === null)
  const data: StackSegment[] = stages.map(([k, v]) => ({ key: k, label: SLEEP_STAGE_LABEL[k], value: v ?? 0, color: SLEEP_STAGE_COLOR[k] }))
  return (
    <Card title="Schlafphasen">
      {missing ? (
        <>
          <p className="lg" style={{ marginBottom: 'var(--sp-2)' }}>Phasen nicht verfügbar</p>
          <p className="sm">
            Für diese Nacht hat Garmin keine Schlafphasen geliefert. Die Gesamtschlafzeit von {fmtDuration(row.sleep_asleep_min)} ist trotzdem
            erfasst.
          </p>
        </>
      ) : (
        <>
          <StackedBar data={data} height={18} ariaLabel="Schlafphasen: Wach, Leicht, Tief, REM" />
          <p className="dd-note">Anteile an der Zeit im Bett ({fmtDuration(data.reduce((s, d) => s + d.value, 0))}).</p>
        </>
      )}
    </Card>
  )
}

const REST_MAX = 70
function RestorativeCard({ row }: { row: DailyMetricsRow }) {
  const pct = row.restorative_pct
  const deepRem = row.sleep_deep_min !== null && row.sleep_rem_min !== null ? row.sleep_deep_min + row.sleep_rem_min : null
  const status = pct === null ? null : pct < 40 ? 'Unter dem Zielbereich' : pct > 50 ? 'Über dem Zielbereich' : 'Im Zielbereich'
  const statusColor = pct === null ? 'var(--text-3)' : pct >= 40 && pct <= 50 ? 'var(--ok)' : 'var(--text-2)'
  const at = (v: number) => `${Math.min(100, Math.max(0, (v / REST_MAX) * 100))}%`
  return (
    <Card title="Erholsamer Schlaf">
      <div className="row-between" style={{ alignItems: 'baseline' }}>
        <span className="xl num" style={{ color: pct === null ? 'var(--text-3)' : 'var(--text)' }}>{pct !== null ? `${fmtNum(pct, 0)} %` : DASH}</span>
        <span className="sm" style={{ color: statusColor, fontWeight: 'var(--fw-semi)' }}>{status ?? 'Phasen nicht verfügbar'}</span>
      </div>
      <div className="dd-meter" role="img" aria-label={`Erholsamer Schlaf ${pct !== null ? fmtNum(pct, 0) + ' Prozent' : 'keine Angabe'}, Zielbereich 40 bis 50 Prozent`}>
        <div className="dd-meter__corridor" style={{ left: at(40), width: `calc(${at(50)} - ${at(40)})` }} />
        {pct !== null ? <div className="dd-meter__fill" style={{ width: at(pct), background: SLEEP_COLOR }} /> : null}
      </div>
      <div className="dd-meter__ticks" aria-hidden="true">
        <span style={{ left: 0 }}>0 %</span>
        <span style={{ left: at(40) }}>40 %</span>
        <span style={{ left: at(50) }}>50 %</span>
        <span style={{ left: '100%' }}>{REST_MAX} %</span>
      </div>
      <p className="dd-note">
        Zielbereich 40–50 % (markiert). Tief- plus REM-Schlaf{deepRem !== null ? `: ${fmtDuration(deepRem)}` : ''}, bezogen auf die Schlafzeit.
      </p>
    </Card>
  )
}

function TilesCard({ row }: { row: DailyMetricsRow }) {
  return (
    <section>
      <h2 className="label" style={{ margin: '0 0 var(--sp-3) var(--sp-1)' }}>Kennzahlen der Nacht</h2>
      <div className="dd-tiles dd-tiles--4">
        <StatTile label="Effizienz" value={row.sleep_efficiency !== null ? fmtNum(row.sleep_efficiency, 0) : null} unit="%" sub="geschlafen / im Bett" />
        <StatTile label="Konsistenz" value={row.sleep_consistency !== null ? fmtNum(row.sleep_consistency, 0) : null} unit="%" sub="Bett- und Aufwachzeit" />
        <StatTile label="Bettzeit" value={row.sleep_start ? fmtTime(row.sleep_start) : null} sub={row.sleep_in_bed_min !== null ? `Zeit im Bett ${fmtDuration(row.sleep_in_bed_min)}` : undefined} />
        <StatTile label="Aufwachzeit" value={row.sleep_end ? fmtTime(row.sleep_end) : null} />
        <StatTile label="Atemfrequenz" value={row.respiration_rate !== null ? fmtNum(row.respiration_rate, 1) : null} unit="/min" />
        <StatTile
          label="SpO2" value={row.spo2_avg !== null ? fmtNum(row.spo2_avg, 0) : null} unit="%"
          sub={row.spo2_min !== null ? `Minimum ${fmtNum(row.spo2_min, 0)} %` : undefined}
        />
        <StatTile label="Garmin-Score" value={row.garmin_sleep_score !== null ? fmtInt(row.garmin_sleep_score) : null} color="var(--text-2)" sub="Schlafscore (Gegencheck)" />
        <StatTile label="Nickerchen" value={row.nap_min !== null ? fmtNum(row.nap_min, 0) : null} unit={row.nap_min !== null ? 'min' : undefined} sub="senkt nächsten Bedarf" />
      </div>
    </section>
  )
}

// ---------------------------------------------------------------------------------------------------------------

const fmtSleepAxis = (m: number): string => (m % 60 === 0 ? `${m / 60} h` : fmtDuration(m))

function HistoryCard({ rows, from, date, events }: { rows: readonly DailyMetricsRow[]; from: ISODate; date: ISODate; events: EventRow[] }) {
  const asleep = dailySeries(rows, from, date, (r) => r.sleep_asleep_min).map((p) => ({ ...p, color: p.x === date ? SLEEP_COLOR : 'var(--sleep-deep)' }))
  const need = dailySeries(rows, from, date, (r) => r.sleep_need_min)
  const has = asleep.some((p) => p.y !== null)
  return (
    <Card title="Schlaf – 14 Nächte gegen Bedarf">
      {has ? (
        <>
          <BarChart
            data={asleep} line={need} lineColor="var(--text)" lineLabel="Bedarf" label="Geschlafen" xDomain={[from, date]}
            yDomain={[0, 600]} yTicks={[0, 180, 360, 540]} formatY={fmtSleepAxis} height={200} events={events}
            ariaLabel="Geschlafene Zeit der letzten 14 Nächte gegen den Schlafbedarf"
          />
          <ul className="event-legend" aria-label="Legende">
            <li className="event-legend__item"><span className="dot" style={{ background: SLEEP_COLOR }} />Geschlafen</li>
            <li className="event-legend__item">
              <svg width="18" height="6" aria-hidden="true"><line x1="0" x2="18" y1="3" y2="3" stroke="var(--text)" strokeWidth="2" strokeDasharray="4 3" /></svg>Bedarf
            </li>
          </ul>
          {events.length ? <EventLegend types={Array.from(new Set(events.map((e) => e.type)))} /> : null}
        </>
      ) : (
        <p className="muted">In den letzten 14 Nächten liegen keine Schlafdaten vor.</p>
      )}
    </Card>
  )
}
