import { useCallback, useState, type FormEvent } from 'react'
import { Card } from '../components/Card.tsx'
import { EmptyState, Loadable, SkeletonCard } from '../components/EmptyState.tsx'
import { EventTypeIcon, Icon } from '../components/Icon.tsx'
import { InfoSheet } from '../components/InfoSheet.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { useData } from '../data/DataContext.tsx'
import { toDataError } from '../data/DataSource.ts'
import { isISODate, todayISO } from '../lib/dates.ts'
import {
  EVENT_TYPES, EVENT_TYPE_COLOR, EVENT_TYPE_LABEL, eventEnd, eventRelativeText,
} from '../lib/eventTypes.ts'
import { fmtDateNumeric } from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import type { EventRow, EventType, ISODate } from '../types/db.ts'
import './Events.css'

const LABEL_MAX = 60
const NOTE_MAX = 500

type Editing = { kind: 'new' } | { kind: 'edit'; event: EventRow } | null

/** Zeitraum mit Jahr: "24.11.2026" oder "24.11.2026 – 26.11.2026". */
const rangeWithYear = (e: EventRow): string =>
  e.end_date && e.end_date !== e.start_date ? `${fmtDateNumeric(e.start_date)} – ${fmtDateNumeric(e.end_date)}` : fmtDateNumeric(e.start_date)

/** Ereignisse (SPEC 6.3): Liste sowie Formular zum Anlegen, Bearbeiten und Löschen von Markern für die Trend-Diagramme. */
export default function Events() {
  const data = useData()
  const today = todayISO()
  const q = useAsync(() => data.getEvents(), [data])
  const [editing, setEditing] = useState<Editing>(null)
  const [flash, setFlash] = useState<string | null>(null)

  const closeSheet = useCallback(() => setEditing(null), [])
  const done = (text: string) => {
    setEditing(null)
    setFlash(text)
    q.reload()
  }

  return (
    <div className="stack">
      <PageHeader
        title="Ereignisse" subtitle="Marker erscheinen in allen Trend-Diagrammen"
        right={
          <button type="button" className="btn btn--sm" onClick={() => { setFlash(null); setEditing({ kind: 'new' }) }}>
            <Icon name="plus" size={18} /> Neu
          </button>
        }
      />
      {flash ? <p className="form-ok events__flash" role="status">{flash}</p> : null}
      <Loadable q={q} skeleton={<SkeletonCard height={280} />}>
        {(events) => {
          if (events.length === 0) {
            return (
              <EmptyState
                title="Noch keine Ereignisse" icon="events"
                action={<button type="button" className="btn" onClick={() => setEditing({ kind: 'new' })}><Icon name="plus" size={18} /> Ereignis hinzufügen</button>}
              >
                Lege Klausuren, Wettkämpfe, Reisen oder Krankheitstage an. Sie erscheinen als Marker in allen Trend-Diagrammen.
              </EmptyState>
            )
          }
          const upcoming = events.filter((e) => eventEnd(e) >= today).sort((a, b) => a.start_date.localeCompare(b.start_date))
          const past = events.filter((e) => eventEnd(e) < today).sort((a, b) => b.start_date.localeCompare(a.start_date))
          return (
            <div className="grid grid-2 events__cols">
              {upcoming.length ? (
                <Card title="Aktuell und anstehend"><EventList events={upcoming} today={today} onOpen={(event) => setEditing({ kind: 'edit', event })} /></Card>
              ) : null}
              {past.length ? (
                <Card title="Vergangen"><EventList events={past} today={today} onOpen={(event) => setEditing({ kind: 'edit', event })} /></Card>
              ) : null}
            </div>
          )
        }}
      </Loadable>

      <InfoSheet
        open={editing !== null} onClose={closeSheet}
        title={editing?.kind === 'edit' ? 'Ereignis bearbeiten' : 'Ereignis hinzufügen'}
      >
        {editing ? (
          <EventForm
            key={editing.kind === 'edit' ? editing.event.id : 'new'}
            event={editing.kind === 'edit' ? editing.event : null}
            today={today}
            onCancel={closeSheet}
            onSaved={() => done('Ereignis gespeichert.')}
            onDeleted={() => done('Ereignis gelöscht.')}
          />
        ) : null}
      </InfoSheet>
    </div>
  )
}

function EventList({ events, today, onOpen }: { events: EventRow[]; today: ISODate; onOpen: (e: EventRow) => void }) {
  return (
    <div className="list">
      {events.map((e) => (
        <button key={e.id} type="button" className="list__row events__row" onClick={() => onOpen(e)} aria-label={`${e.label}, ${EVENT_TYPE_LABEL[e.type]}, ${rangeWithYear(e)}. Bearbeiten`}>
          <span className="list__icon" style={{ color: EVENT_TYPE_COLOR[e.type], background: `color-mix(in srgb, ${EVENT_TYPE_COLOR[e.type]} 16%, var(--surface-2))` }}>
            <EventTypeIcon type={e.type} size={22} />
          </span>
          <span className="list__text">
            <span className="list__title events__title">{e.label}</span>
            <span className="list__sub events__sub">{EVENT_TYPE_LABEL[e.type]} · {rangeWithYear(e)} · {eventRelativeText(e, today)}</span>
            {e.note ? <span className="list__sub events__note-preview">{e.note}</span> : null}
          </span>
          <Icon name="chevron-right" className="list__chev" />
        </button>
      ))}
    </div>
  )
}

function EventForm({ event, today, onCancel, onSaved, onDeleted }: {
  event: EventRow | null; today: ISODate; onCancel: () => void; onSaved: () => void; onDeleted: () => void
}) {
  const data = useData()
  const [type, setType] = useState<EventType>(event?.type ?? 'exam')
  const [label, setLabel] = useState(event?.label ?? '')
  const [start, setStart] = useState<string>(event?.start_date ?? today)
  const [end, setEnd] = useState<string>(event?.end_date ?? '')
  const [note, setNote] = useState(event?.note ?? '')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)

  const validate = (): string | null => {
    const l = label.trim()
    if (!l) return 'Bitte eine Bezeichnung eingeben.'
    if (l.length > LABEL_MAX) return `Die Bezeichnung darf höchstens ${LABEL_MAX} Zeichen lang sein.`
    if (!isISODate(start)) return 'Bitte ein gültiges Startdatum wählen.'
    if (end !== '' && !isISODate(end)) return 'Bitte ein gültiges Enddatum wählen oder das Feld leeren.'
    if (end !== '' && end < start) return 'Das Ende liegt vor dem Start.'
    return null
  }

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    const problem = validate()
    if (problem) return setError(problem)
    setBusy(true)
    setError(null)
    try {
      await data.saveEvent({
        ...(event ? { id: event.id } : {}),
        type, label: label.trim(), start_date: start, end_date: end === '' ? null : end, note: note.trim() === '' ? null : note.trim(),
      })
      onSaved()
    } catch (err) {
      setError(toDataError(err).message)
      setBusy(false)
    }
  }

  const doDelete = async () => {
    if (!event) return
    setBusy(true)
    setError(null)
    try {
      await data.deleteEvent(event.id)
      onDeleted()
    } catch (err) {
      setError(toDataError(err).message)
      setBusy(false)
      setConfirmDelete(false)
    }
  }

  return (
    <form className="events__form" onSubmit={(e) => void onSubmit(e)} noValidate>
      <div className="field">
        <span className="field__label" id="ev-type-l">Typ</span>
        <div className="events__types" role="radiogroup" aria-labelledby="ev-type-l">
          {EVENT_TYPES.map((t) => (
            <button
              key={t} type="button" role="radio" aria-checked={t === type} className={`events__type${t === type ? ' is-on' : ''}`}
              style={{ ['--ev-color' as string]: EVENT_TYPE_COLOR[t] }} onClick={() => setType(t)}
            >
              <EventTypeIcon type={t} size={20} />
              <span>{EVENT_TYPE_LABEL[t]}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="field">
        <label className="field__label" htmlFor="ev-label">Bezeichnung</label>
        <input
          id="ev-label" className="input" type="text" maxLength={LABEL_MAX} value={label} placeholder="z. B. Klausur Mathe"
          onChange={(e) => { setLabel(e.target.value); setError(null) }} aria-describedby="ev-label-count" autoComplete="off"
        />
        <span className="field__hint num" id="ev-label-count">{label.length}/{LABEL_MAX}</span>
      </div>

      <div className="events__dates">
        <div className="field">
          <label className="field__label" htmlFor="ev-start">Start</label>
          <input id="ev-start" className="input" type="date" required value={start} onChange={(e) => { setStart(e.target.value); setError(null) }} />
        </div>
        <div className="field">
          <label className="field__label" htmlFor="ev-end">Ende (optional)</label>
          <input id="ev-end" className="input" type="date" value={end} min={start || undefined} onChange={(e) => { setEnd(e.target.value); setError(null) }} />
        </div>
      </div>
      {end !== '' ? (
        <div className="events__clear">
          <button type="button" className="btn btn--link btn--sm" onClick={() => setEnd('')}>Kein Ende (eintägig)</button>
        </div>
      ) : null}

      <div className="field">
        <label className="field__label" htmlFor="ev-note">Notiz (optional)</label>
        <textarea id="ev-note" className="input events__textarea" maxLength={NOTE_MAX} rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>

      {error ? <p className="form-error" role="alert">{error}</p> : null}

      {confirmDelete && event ? (
        <div className="events__confirm" role="alertdialog" aria-label="Löschen bestätigen">
          <p>Ereignis „{event.label}“ wirklich löschen? Das lässt sich nicht rückgängig machen.</p>
          <div className="row-wrap">
            <button type="button" className="btn btn--danger btn--sm" disabled={busy} onClick={() => void doDelete()}>
              <Icon name="trash" size={18} /> Ja, löschen
            </button>
            <button type="button" className="btn btn--ghost btn--sm" disabled={busy} onClick={() => setConfirmDelete(false)}>Abbrechen</button>
          </div>
        </div>
      ) : (
        <div className="events__actions">
          <button type="submit" className="btn" disabled={busy}>{busy ? 'Speichern …' : 'Speichern'}</button>
          <button type="button" className="btn btn--ghost" disabled={busy} onClick={onCancel}>Abbrechen</button>
          {event ? (
            <button type="button" className="btn btn--danger events__delete" disabled={busy} onClick={() => setConfirmDelete(true)}>
              <Icon name="trash" size={18} /> Löschen
            </button>
          ) : null}
        </div>
      )}
    </form>
  )
}
