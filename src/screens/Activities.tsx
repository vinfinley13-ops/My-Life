import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Card } from '../components/Card.tsx'
import { EmptyState, Loadable, SkeletonCard } from '../components/EmptyState.tsx'
import { Icon } from '../components/Icon.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { useData } from '../data/DataContext.tsx'
import { addDays, startOfWeek, todayISO } from '../lib/dates.ts'
import { DASH, fmtDateTime, fmtDateRange, fmtDurationSec, fmtDurationShort, fmtInt, fmtStrain } from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import { sum } from '../lib/stats.ts'
import type { ActivityRow, ISODate } from '../types/db.ts'
import { activityIcon, activityName, isoWeek } from './activityUi.ts'
import './Activities.css'

const STEP_DAYS = 90
const MAX_DAYS = 360

interface WeekGroup {
  key: ISODate
  items: ActivityRow[]
}

function groupByWeek(acts: readonly ActivityRow[]): WeekGroup[] {
  const map = new Map<ISODate, ActivityRow[]>()
  for (const a of acts) {
    const k = startOfWeek(a.date)
    const list = map.get(k)
    if (list) list.push(a)
    else map.set(k, [a])
  }
  return [...map.entries()].sort((a, b) => (a[0] < b[0] ? 1 : -1)).map(([key, items]) => ({ key, items }))
}

/** Aktivitäten (SPEC 6.3): nach Kalenderwoche gruppiert, je Zeile Symbol, Name, Datum/Uhrzeit, Dauer, Ø/Max HF und Strain der Einheit. */
export default function Activities() {
  const data = useData()
  const today = todayISO()
  const [spanDays, setSpanDays] = useState(STEP_DAYS)
  const from = addDays(today, -(spanDays - 1))
  const q = useAsync(() => data.getActivities(from, today), [data, from, today])
  const groups = useMemo(() => (q.data ? groupByWeek(q.data) : []), [q.data])

  const more = spanDays < MAX_DAYS ? (
    <button type="button" className="btn btn--secondary btn--sm" disabled={q.loading} onClick={() => setSpanDays((d) => Math.min(MAX_DAYS, d + STEP_DAYS))}>
      Weitere {STEP_DAYS} Tage laden
    </button>
  ) : null

  return (
    <div className="stack">
      <PageHeader
        title="Aktivitäten" back="/more"
        subtitle={q.data ? `${q.data.length} ${q.data.length === 1 ? 'Einheit' : 'Einheiten'} in den letzten ${spanDays} Tagen` : undefined}
      />
      <Loadable q={q} skeleton={<><SkeletonCard height={200} /><SkeletonCard height={200} /></>}>
        {(acts) =>
          acts.length === 0 ? (
            <EmptyState title="Keine Aktivitäten" icon="activities" action={more}>
              In den letzten {spanDays} Tagen wurden keine Aktivitäten erfasst. Garmin erkennt Einheiten automatisch; sie erscheinen nach dem nächsten Sync.
            </EmptyState>
          ) : (
            <div className="stack" style={{ opacity: q.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
              {groups.map((g) => <WeekCard key={g.key} group={g} today={today} />)}
              <div className="acts__more">
                <p className="sm">Angezeigt: letzte {spanDays} Tage</p>
                {more}
              </div>
            </div>
          )
        }
      </Loadable>
    </div>
  )
}

function weekTitle(key: ISODate, today: ISODate): string {
  const cur = startOfWeek(today)
  if (key === cur) return 'Diese Woche'
  if (key === addDays(cur, -7)) return 'Letzte Woche'
  return `KW ${isoWeek(key)}`
}

function WeekCard({ group, today }: { group: WeekGroup; today: ISODate }) {
  const totalMin = sum(group.items.map((a) => (a.duration_s !== null ? a.duration_s / 60 : null)))
  const n = group.items.length
  return (
    <Card
      title={`${weekTitle(group.key, today)} · ${fmtDateRange(group.key, addDays(group.key, 6))}`}
      action={<span className="acts__sum num">{n} {n === 1 ? 'Einheit' : 'Einheiten'} · {fmtDurationShort(totalMin)}</span>}
    >
      <div className="acts__list">
        {group.items.map((a) => <ActivityRowLink key={a.garmin_activity_id} a={a} />)}
      </div>
    </Card>
  )
}

function ActivityRowLink({ a }: { a: ActivityRow }) {
  const dur = fmtDurationSec(a.duration_s)
  const avg = a.avg_hr !== null ? fmtInt(a.avg_hr) : DASH
  const max = a.max_hr !== null ? fmtInt(a.max_hr) : DASH
  return (
    <Link to={`/activities/${a.garmin_activity_id}`} className="act">
      <span className="list__icon"><Icon name={activityIcon(a.type_key)} /></span>
      <span className="act__main">
        <span className="act__name">{activityName(a)}</span>
        <span className="act__when num">{fmtDateTime(a.start_at)}</span>
        <span className="act__meta num">{dur} · Ø {avg} / Max {max} bpm</span>
      </span>
      <span className="act__stat act__stat--wide"><span className="act__k">Dauer</span><span className="num">{dur}</span></span>
      <span className="act__stat act__stat--wide"><span className="act__k">Ø HF</span><span className="num">{avg}{a.avg_hr !== null ? ' bpm' : ''}</span></span>
      <span className="act__stat act__stat--wide"><span className="act__k">Max. HF</span><span className="num">{max}{a.max_hr !== null ? ' bpm' : ''}</span></span>
      <span className="act__strain">
        <strong className="num">{fmtStrain(a.strain_activity)}</strong>
        <span className="act__k">Strain</span>
      </span>
      <Icon name="chevron-right" className="list__chev" />
    </Link>
  )
}
