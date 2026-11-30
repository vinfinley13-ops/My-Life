import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useSettings } from '../app/SettingsContext.tsx'
import { ApproxNote } from '../components/ScoringInfo.tsx'
import { BarChart } from '../components/charts/BarChart.tsx'
import { EventLegend } from '../components/charts/EventMarkers.tsx'
import { Heatmap } from '../components/charts/Heatmap.tsx'
import { Sparkline } from '../components/charts/Sparkline.tsx'
import { ZoneBar } from '../components/charts/ZoneBar.tsx'
import { Card } from '../components/Card.tsx'
import { Chip } from '../components/Chip.tsx'
import { ErrorCard, NoDataState, SkeletonCard } from '../components/EmptyState.tsx'
import { Icon } from '../components/Icon.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { Segment } from '../components/Segment.tsx'
import { StatTile } from '../components/StatTile.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays, addMonths, minDate, minutesToTimeOfDay, startOfMonth, todayISO } from '../lib/dates.ts'
import {
  WEEKDAY_LABELS_SHORT, fmtDateShort, fmtDuration, fmtNum, fmtPct, fmtSigned, fmtStrain, fmtTimeOfDay, monthName,
} from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import { dailySeries, mean } from '../lib/stats.ts'
import {
  HEAT_EMPTY, recoveryColor, recoveryHeatColor, sleepHeatColor, strainHeatColor,
} from '../lib/zones.ts'
import type { DailyMetricsRow, EventRow, ISODate } from '../types/db.ts'
import { healthspanParts, inRange, meanBedAndWake, periodOf, type Period, type ReportMode } from './reportsCalc.ts'
import './Reports.css'

type HeatMetric = 'recovery' | 'strain' | 'sleep'

const HEAT: Record<HeatMetric, {
  label: string
  pick: (r: DailyMetricsRow) => number | null
  colorOf: (v: number | null) => string
  format: (v: number) => string
  legend: { label: string; color: string }[]
}> = {
  recovery: {
    label: 'Recovery', pick: (r) => r.recovery, colorOf: recoveryHeatColor, format: (v) => fmtPct(v),
    legend: [
      { label: 'Rot 1–33', color: 'var(--rec-red)' }, { label: 'Gelb 34–66', color: 'var(--rec-yellow)' },
      { label: 'Grün 67–99', color: 'var(--rec-green)' }, { label: 'Keine Daten', color: HEAT_EMPTY },
    ],
  },
  strain: {
    label: 'Strain', pick: (r) => r.strain, colorOf: strainHeatColor, format: (v) => fmtStrain(v),
    legend: [
      { label: 'unter 6', color: strainHeatColor(3) }, { label: '6–9', color: strainHeatColor(8) }, { label: '10–13', color: strainHeatColor(12) },
      { label: '14–17', color: strainHeatColor(16) }, { label: 'ab 18', color: strainHeatColor(19) }, { label: 'Keine Daten', color: HEAT_EMPTY },
    ],
  },
  sleep: {
    label: 'Schlafleistung', pick: (r) => r.sleep_performance, colorOf: sleepHeatColor, format: (v) => fmtPct(v),
    legend: [
      { label: 'unter 50 %', color: sleepHeatColor(40) }, { label: '50–69', color: sleepHeatColor(60) }, { label: '70–84', color: sleepHeatColor(75) },
      { label: '85–99', color: sleepHeatColor(90) }, { label: '100 %', color: sleepHeatColor(100) }, { label: 'Keine Daten', color: HEAT_EMPTY },
    ],
  },
}

/** Berichte (SPEC 6.3): Woche oder Monat mit Durchschnitten, Vergleich zur Vorperiode, Heatmaps und Healthspan-Light. */
export default function Reports() {
  const data = useData()
  const today = todayISO()
  const [mode, setMode] = useState<ReportMode>('week')
  const [anchor, setAnchor] = useState<ISODate>(today)
  const period = periodOf(mode, anchor)
  const effTo = minDate(period.to, today)
  // Abrufbereich: Woche = 8 Wochen für die Heatmaps, Monat = 12 Monate (deckt auch die Vorperiode und die 30 Tage des Healthspan ab)
  const fetchFrom = mode === 'week' ? addDays(period.from, -49) : startOfMonth(addMonths(period.from, -11))
  const key = `${fetchFrom}|${effTo}`
  const q = useAsync(async () => ({ key, rows: await data.getDailyRange(fetchFrom, effTo) }), [data, key])
  const ready = q.data && q.data.key === key ? q.data.rows : null
  const eventsQ = useAsync(async () => ({ key, rows: await data.getEvents(fetchFrom, effTo) }), [data, key])
  const events = eventsQ.data && eventsQ.data.key === key ? eventsQ.data.rows : []
  const isCurrent = period.from <= today && today <= period.to
  const unit = mode === 'week' ? 'Woche' : 'Monat'

  return (
    <div className="stack">
      <PageHeader title="Berichte" subtitle="Wochen- und Monatsbericht" />
      <Segment<ReportMode>
        ariaLabel="Zeitraum" value={mode} onChange={(m) => { setMode(m); setAnchor(today) }}
        options={[{ value: 'week', label: 'Woche' }, { value: 'month', label: 'Monat' }]}
      />
      <div className="datenav reports__nav">
        <button type="button" className="iconbtn" aria-label={mode === 'week' ? 'Vorherige Woche' : 'Vorheriger Monat'} onClick={() => setAnchor(addDays(period.from, -1))}>
          <Icon name="chevron-left" />
        </button>
        <div className="datenav__text">
          <div className="datenav__title" data-testid="period-title">{period.title}</div>
          <div className="datenav__sub">
            {isCurrent ? (mode === 'week' ? 'Aktuelle Woche (bis heute)' : 'Aktueller Monat (bis heute)') : mode === 'week' ? 'Montag bis Sonntag' : 'Kalendermonat'}
          </div>
        </div>
        <button type="button" className="iconbtn" aria-label={mode === 'week' ? 'Nächste Woche' : 'Nächster Monat'} disabled={period.to >= today} onClick={() => setAnchor(addDays(period.to, 1))}>
          <Icon name="chevron-right" />
        </button>
      </div>
      {!isCurrent ? (
        <div className="reports__jump">
          <button type="button" className="btn btn--link btn--sm" onClick={() => setAnchor(today)}>Zur aktuellen {unit === 'Woche' ? 'Woche' : 'Monat'}</button>
        </div>
      ) : null}

      {q.error && !q.data ? (
        <ErrorCard error={q.error} onRetry={q.reload} />
      ) : !ready ? (
        <>
          <SkeletonCard height={150} />
          <SkeletonCard height={220} />
        </>
      ) : ready.length === 0 && isCurrent ? (
        <NoDataState />
      ) : (
        <ReportBody rows={ready} events={events} period={period} today={today} />
      )}
      <ApproxNote />
    </div>
  )
}

// ---------- Hilfskomponenten ----------

function Delta({ cur, prev, fmt, eps, goodUp, prevLabel }: {
  cur: number | null; prev: number | null; fmt: (d: number) => string; eps: number; goodUp: boolean | null; prevLabel: string
}) {
  if (cur === null || prev === null) return <span className="reports__delta is-none">Kein Vergleich mit {prevLabel}</span>
  const d = cur - prev
  if (Math.abs(d) < eps) return <span className="reports__delta">unverändert ggü. {prevLabel}</span>
  const up = d > 0
  const color = goodUp === null ? 'var(--text-2)' : up === goodUp ? 'var(--ok)' : 'var(--warn)'
  return (
    <span className="reports__delta" style={{ color }} data-dir={up ? 'up' : 'down'}>
      <Icon name={up ? 'arrow-up' : 'arrow-down'} size={14} />
      <span className="num">{fmt(d)}</span>
      <span className="reports__delta-label"> ggü. {prevLabel}</span>
    </span>
  )
}

const avg = (rows: readonly DailyMetricsRow[], pick: (r: DailyMetricsRow) => number | null): number | null => mean(rows.map(pick))

// ---------- Inhalt ----------

function ReportBody({ rows, events, period, today }: { rows: DailyMetricsRow[]; events: EventRow[]; period: Period; today: ISODate }) {
  const { settings } = useSettings()
  const effTo = minDate(period.to, today)
  const cur = rows.filter((r) => inRange(r, period.from, period.to))
  const prev = rows.filter((r) => inRange(r, period.prevFrom, period.prevTo))
  const prevLabel = period.mode === 'week' ? 'Vorwoche' : 'Vormonat'

  if (cur.length === 0) {
    return (
      <Card>
        <p className="muted">Für diesen Zeitraum liegen keine Daten vor.</p>
        <p className="sm" style={{ marginTop: 'var(--sp-2)' }}>Mit den Pfeilen oben kannst du zu einem anderen Zeitraum wechseln.</p>
      </Card>
    )
  }

  const rec = avg(cur, (r) => r.recovery)
  const strain = avg(cur, (r) => r.strain)
  const asleep = avg(cur, (r) => r.sleep_asleep_min)
  const need = avg(cur, (r) => r.sleep_need_min)
  const perf = avg(cur, (r) => r.sleep_performance)
  const prevRec = avg(prev, (r) => r.recovery)
  const prevStrain = avg(prev, (r) => r.strain)
  const prevAsleep = avg(prev, (r) => r.sleep_asleep_min)
  const cons = avg(cur, (r) => r.sleep_consistency)
  const prevCons = avg(prev, (r) => r.sleep_consistency)
  const sleepFill = asleep !== null && need !== null && need > 0 ? Math.min(100, (asleep / need) * 100) : null

  // Strain je Wochentag
  const weekdayData = WEEKDAY_LABELS_SHORT.map((_, i) => {
    const vals = cur.filter((r) => (new Date(`${r.date}T00:00:00Z`).getUTCDay() + 6) % 7 === i).map((r) => r.strain)
    return { x: i, y: mean(vals) }
  })

  // Zeit in HF-Zonen (Summe)
  const zoneRows = cur.filter((r) => r.zone_seconds && r.zone_seconds.length >= 6)
  const zoneSum = zoneRows.length ? [0, 1, 2, 3, 4, 5].map((z) => zoneRows.reduce((s, r) => s + (r.zone_seconds as number[])[z], 0)) : null

  // Konsistenz, Bett-/Aufwachzeit
  const { bed, wake } = meanBedAndWake(cur)
  const consSeries = dailySeries(cur, period.from, effTo, (r) => r.sleep_consistency)

  // Beste / schwächste Tage
  const extremes = (pick: (r: DailyMetricsRow) => number | null) => {
    const withVal = cur.filter((r) => pick(r) !== null)
    if (withVal.length < 2) return null
    const sorted = [...withVal].sort((a, b) => (pick(b) as number) - (pick(a) as number))
    return { best: sorted[0], worst: sorted[sorted.length - 1] }
  }
  const recEx = extremes((r) => r.recovery)
  const sleepEx = extremes((r) => r.sleep_performance)

  // Heatmap-Bereich
  const heatFrom = period.mode === 'week' ? addDays(period.from, -49) : period.from
  const heatTitle = period.mode === 'week' ? '8 Wochen' : `${monthName(Number(period.from.slice(5, 7)))}`

  // Healthspan
  const hsRow = [...rows].reverse().find((r) => r.date <= effTo && r.healthspan_score !== null) ?? null
  const hsParts = hsRow ? healthspanParts(rows, hsRow.date, settings?.sex ?? 'male') : null

  return (
    <>
      <div className="reports__tiles">
        <StatTile
          label="Ø Recovery" value={fmtPct(rec)} color={rec === null ? undefined : recoveryColor(rec)}
          sub={<Delta cur={rec} prev={prevRec} fmt={(d) => `${fmtSigned(d, 1)} Prozentpunkte`} eps={0.5} goodUp prevLabel={prevLabel} />}
        />
        <StatTile
          label="Ø Strain" value={fmtStrain(strain)} color={strain === null ? undefined : 'var(--strain)'}
          sub={<Delta cur={strain} prev={prevStrain} fmt={(d) => fmtSigned(d, 1)} eps={0.05} goodUp={null} prevLabel={prevLabel} />}
        />
        <div className="reports__tile-wide">
          <StatTile
            label="Ø Schlaf vs. Bedarf" value={fmtDuration(asleep)} color={asleep === null ? undefined : 'var(--sleep)'}
            sub={
              <>
                <span>Bedarf {fmtDuration(need)} · Leistung {fmtPct(perf)}</span>
                <Delta cur={asleep} prev={prevAsleep} fmt={(d) => `${fmtSigned(Math.round(d), 0)} min`} eps={1} goodUp prevLabel={prevLabel} />
              </>
            }
          >
            {sleepFill !== null ? (
              <div className="reports__meter" role="img" aria-label={`Geschlafen: ${fmtPct(sleepFill)} des Bedarfs`}>
                <div className="reports__meter-fill" style={{ width: `${sleepFill}%` }} />
              </div>
            ) : null}
          </StatTile>
        </div>
      </div>
      <p className="xs reports__cover">
        {cur.length} von {period.length} Tagen mit Daten{period.to > today ? ` (Zeitraum läuft noch bis ${fmtDateShort(period.to)})` : ''}. Durchschnitte nur über Tage mit Wert.
      </p>

      <div className="grid grid-2 reports__pair">
        <Card title={period.mode === 'week' ? 'Strain je Wochentag' : 'Ø Strain je Wochentag'}>
          <BarChart
            categories={[...WEEKDAY_LABELS_SHORT]} data={weekdayData} yDomain={[0, 21]} yTicks={[0, 7, 14, 21]} height={170}
            xTicks={[0, 1, 2, 3, 4, 5, 6]} formatX={(x) => WEEKDAY_LABELS_SHORT[x as number] ?? ''}
            label={period.mode === 'week' ? 'Strain' : 'Ø Strain'} formatY={(v) => fmtNum(v, 1)} ariaLabel="Strain je Wochentag"
          />
        </Card>
        <Card title="Zeit in Herzfrequenzzonen">
          <ZoneBar zoneSeconds={zoneSum} />
          {zoneSum ? <p className="xs" style={{ marginTop: 'var(--sp-3)' }}>Summe im Zeitraum, Zone 1–5 (Anteil der Herzfrequenzreserve, eigene Grenzen).</p> : null}
        </Card>
      </div>

      <div className="grid grid-2 reports__pair">
        <Card title="Schlafkonsistenz">
          <div className="reports__cons">
            <div className="xl num" data-testid="consistency">{fmtPct(cons)}</div>
            <Delta cur={cons} prev={prevCons} fmt={(d) => `${fmtSigned(d, 1)} Prozentpunkte`} eps={0.5} goodUp prevLabel={prevLabel} />
          </div>
          {consSeries.some((p) => p.y !== null) ? (
            <Sparkline
              data={consSeries.map((p) => p.y)} dates={consSeries.map((p) => p.x)} height={56} color="var(--sleep)" yDomain={[0, 100]}
              events={events} unit=" %" formatY={(v) => fmtNum(v, 0)} ariaLabel="Schlafkonsistenz je Tag"
            />
          ) : null}
          <div className="kv"><span>Ø Einschlafzeit</span><span>{bed === null ? '–' : fmtTimeOfDay(minutesToTimeOfDay(bed))}</span></div>
          <div className="kv"><span>Ø Aufwachzeit</span><span>{wake === null ? '–' : fmtTimeOfDay(minutesToTimeOfDay(wake))}</span></div>
          <p className="xs" style={{ marginTop: 'var(--sp-2)' }}>Wie ähnlich Bett- und Aufwachzeiten über jeweils 4 Nächte sind (100 % = immer gleich).</p>
        </Card>
        <Card title="Beste und schwächste Tage">
          {recEx || sleepEx ? (
            <div className="list">
              {recEx ? (
                <>
                  <DayRow icon="arrow-up" tone="var(--ok)" label="Beste Recovery" row={recEx.best} value={fmtPct(recEx.best.recovery)} to={`/recovery/${recEx.best.date}`} />
                  <DayRow icon="arrow-down" tone="var(--warn)" label="Schwächste Recovery" row={recEx.worst} value={fmtPct(recEx.worst.recovery)} to={`/recovery/${recEx.worst.date}`} />
                </>
              ) : null}
              {sleepEx ? (
                <>
                  <DayRow icon="arrow-up" tone="var(--ok)" label="Beste Schlafleistung" row={sleepEx.best} value={fmtPct(sleepEx.best.sleep_performance)} to={`/sleep/${sleepEx.best.date}`} />
                  <DayRow icon="arrow-down" tone="var(--warn)" label="Schwächste Schlafleistung" row={sleepEx.worst} value={fmtPct(sleepEx.worst.sleep_performance)} to={`/sleep/${sleepEx.worst.date}`} />
                </>
              ) : null}
            </div>
          ) : (
            <p className="muted">Zu wenige Tage mit Werten für einen Vergleich.</p>
          )}
        </Card>
      </div>

      <div className="grid grid-3 reports__heats">
        {(['recovery', 'strain', 'sleep'] as const).map((m) => (
          <Card key={m} title={`${HEAT[m].label} · ${heatTitle}`}>
            <Heatmap
              data={rows.map((r) => ({ date: r.date, value: HEAT[m].pick(r) }))} from={heatFrom} to={effTo}
              colorOf={HEAT[m].colorOf} formatValue={HEAT[m].format} legend={HEAT[m].legend} maxCell={40}
              ariaLabel={`${HEAT[m].label}-Heatmap`} events={events}
            />
          </Card>
        ))}
      </div>
      {events.length ? <EventLegend types={Array.from(new Set(events.map((e) => e.type)))} /> : null}

      {period.mode === 'month' ? <YearCard rows={rows} events={events} from={startOfMonth(addMonths(period.from, -11))} to={effTo} /> : null}

      <HealthspanCard hsRow={hsRow} parts={hsParts} age={settings?.age ?? null} />
    </>
  )
}

function DayRow({ icon, tone, label, row, value, to }: { icon: 'arrow-up' | 'arrow-down'; tone: string; label: string; row: DailyMetricsRow; value: string; to: string }) {
  return (
    <Link to={to} className="list__row reports__dayrow">
      <span className="list__icon" style={{ color: tone }}><Icon name={icon} /></span>
      <span className="list__text">
        <span className="list__title">{label}</span>
        <span className="list__sub" style={{ display: 'block' }}>{fmtDateShort(row.date)}</span>
      </span>
      <strong className="num">{value}</strong>
      <Icon name="chevron-right" className="list__chev" />
    </Link>
  )
}

function YearCard({ rows, events, from, to }: { rows: DailyMetricsRow[]; events: EventRow[]; from: ISODate; to: ISODate }) {
  const [metric, setMetric] = useState<HeatMetric>('recovery')
  const h = HEAT[metric]
  return (
    <Card title="Letzte 12 Monate">
      <div style={{ marginBottom: 'var(--sp-3)' }}>
        <Segment<HeatMetric>
          ariaLabel="Kennzahl der 12-Monats-Heatmap" value={metric} onChange={setMetric}
          options={[{ value: 'recovery', label: 'Recovery' }, { value: 'strain', label: 'Strain' }, { value: 'sleep', label: 'Schlaf' }]}
        />
      </div>
      <Heatmap
        data={rows.map((r) => ({ date: r.date, value: h.pick(r) }))} from={from} to={to} colorOf={h.colorOf} formatValue={h.format}
        legend={h.legend} ariaLabel={`${h.label}, 12-Monats-Heatmap`} events={events}
      />
    </Card>
  )
}

function HealthspanCard({ hsRow, parts, age }: {
  hsRow: DailyMetricsRow | null
  parts: ReturnType<typeof healthspanParts>
  age: number | null
}) {
  const hsAge = hsRow?.healthspan_age ?? null
  const diff = hsAge !== null && age !== null ? hsAge - age : null
  const tone = diff === null ? 'var(--text-2)' : diff <= 0 ? 'var(--ok)' : 'var(--warn)'
  return (
    <Card title="Healthspan Light" action={<Chip tone="neutral">Spielerei</Chip>}>
      {!hsRow ? (
        <p className="muted">Noch nicht genug Daten: Für das Healthspan-Light braucht es mindestens 14 Tage mit Werten in den letzten 30 Tagen.</p>
      ) : (
        <>
          {hsAge !== null && age !== null ? (
            <div className="reports__hs">
              <div>
                <div className="label">Healthspan-Alter vs. Alter</div>
                <div className="reports__hs-main">
                  <span className="hero num" style={{ color: tone }} data-testid="healthspan-age">{fmtNum(hsAge, 1)}</span>
                  <span className="xl num reports__hs-vs" data-testid="healthspan-vs">vs. {fmtNum(age)}</span>
                </div>
              </div>
              <p className="reports__hs-text">
                {diff !== null && Math.abs(diff) < 0.05
                  ? 'So alt wie dein Kalenderalter.'
                  : `${fmtNum(Math.abs(diff ?? 0), 1)} Jahre ${diff !== null && diff < 0 ? 'jünger' : 'älter'} als dein Kalenderalter.`}
              </p>
            </div>
          ) : (
            <div className="reports__hs">
              <div>
                <div className="label">Gesamtwert</div>
                <div className="hero num">{fmtPct(hsRow.healthspan_score === null ? null : hsRow.healthspan_score * 100)}</div>
              </div>
              <p className="reports__hs-text">
                Trage dein Alter in den <Link to="/settings" className="btn--link">Einstellungen</Link> ein, dann zeigt die Karte ein Healthspan-Alter.
              </p>
            </div>
          )}
          {parts && parts.parts.length ? (
            <div className="reports__parts">
              <div className="label">Teilwerte (letzte 30 Tage)</div>
              {parts.parts.map((p) => (
                <div key={p.key} className="reports__part">
                  <div className="reports__part-head">
                    <span>{p.label}</span>
                    <span className="sm num">{p.detail}</span>
                  </div>
                  <div className="reports__part-track" role="img" aria-label={`${p.label}: ${fmtNum(p.score * 100)} von 100 Punkten`}>
                    <div className="reports__part-fill" style={{ width: `${Math.round(p.score * 100)}%`, background: recoveryColor(p.score * 100) }} />
                  </div>
                </div>
              ))}
            </div>
          ) : null}
        </>
      )}
      <p className="reports__disclaimer">
        <Icon name="info" size={16} />
        <span>Spielerei ohne medizinische Aussage. Grundlage sind Schlaf, Aktivität und Fitness aus öffentlichen Gesundheitsempfehlungen; Krafttraining und Magermasse fehlen mangels Daten.</span>
      </p>
    </Card>
  )
}

