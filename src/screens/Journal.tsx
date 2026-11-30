import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Card } from '../components/Card.tsx'
import { Chip } from '../components/Chip.tsx'
import { DateNav } from '../components/DateNav.tsx'
import { EmptyState, Loadable, SkeletonCard } from '../components/EmptyState.tsx'
import { Icon } from '../components/Icon.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { Segment } from '../components/Segment.tsx'
import { useData } from '../data/DataContext.tsx'
import { toDataError } from '../data/DataSource.ts'
import { addDays, nowMinutesOfDay, todayISO } from '../lib/dates.ts'
import { fmtDateLong, fmtDateTime, fmtNum, fmtPct, fmtSigned } from '../lib/format.ts'
import { useAsync } from '../lib/hooks.ts'
import { IMPACT_COLOR, IMPACT_LABEL, recoveryColor } from '../lib/zones.ts'
import type { ISODate, JournalImpactRow, JournalQuestionRow } from '../types/db.ts'
import './Journal.css'

type Tab = 'day' | 'impacts'
type Answer = 'yes' | 'no' | 'none'

const MIN_PER_GROUP = 5
const sortQuestions = (qs: readonly JournalQuestionRow[]): JournalQuestionRow[] =>
  [...qs].sort((a, b) => a.sort - b.sort || a.created_at.localeCompare(b.created_at))

/** Journal (SPEC 6.3): tägliche Ja/Nein-Fragen mit Sofort-Speichern, Fragen verwalten, Impacts auf die Recovery. */
export default function Journal() {
  const data = useData()
  const today = todayISO()
  const [tab, setTab] = useState<Tab>('day')
  // Standard: gestern, solange es vor 12 Uhr ist (das Verhalten des Vortags ist dann noch aktuell), sonst heute
  const [date, setDate] = useState<ISODate>(() => (nowMinutesOfDay() < 12 * 60 ? addDays(today, -1) : today))
  const [managing, setManaging] = useState(false)
  const questions = useAsync(() => data.getJournalQuestions(), [data])

  return (
    <div className="stack">
      <PageHeader title="Journal" subtitle="Was beeinflusst deine Recovery?" />
      <Segment<Tab>
        ariaLabel="Ansicht" value={tab} onChange={setTab}
        options={[{ value: 'day', label: 'Eintrag' }, { value: 'impacts', label: 'Impacts' }]}
      />
      <Loadable q={questions} skeleton={<SkeletonCard height={320} />}>
        {(qs) =>
          tab === 'day' ? (
            <>
              <DateNav date={date} onChange={setDate} />
              <DayTab date={date} questions={qs} onManage={() => setManaging(true)} />
              <ManageCard open={managing} onToggle={() => setManaging((m) => !m)} questions={qs} onChanged={questions.reload} />
            </>
          ) : (
            <ImpactsTab questions={qs} />
          )
        }
      </Loadable>
    </div>
  )
}

// ---------- Eintrag eines Tages ----------

function DayTab({ date, questions, onManage }: { date: ISODate; questions: JournalQuestionRow[]; onManage: () => void }) {
  const data = useData()
  // Ergebnis trägt sein Datum, damit beim Tageswechsel keine Antworten des alten Tages angezeigt werden
  const entries = useAsync(async () => ({ date, rows: await data.getJournalEntries(date, date) }), [data, date])
  const active = sortQuestions(questions).filter((q) => q.active)
  const stale = entries.data !== undefined && entries.data.date !== date
  return (
    <Loadable q={stale ? { ...entries, data: undefined } : entries} skeleton={<SkeletonCard height={360} />}>
      {({ rows }) => {
        if (!questions.length || !active.length) {
          return (
            <EmptyState title={questions.length ? 'Keine aktiven Fragen' : 'Noch keine Fragen'} icon="journal"
              action={<button type="button" className="btn btn--secondary btn--sm" onClick={onManage}>Fragen verwalten</button>}>
              {questions.length ? 'Aktiviere unten mindestens eine Frage, um Antworten einzutragen.' : 'Lege unten deine erste Frage an – der erste Sync ergänzt außerdem Standardfragen.'}
            </EmptyState>
          )
        }
        const initial: Record<string, boolean> = {}
        for (const e of rows) initial[e.question_id] = e.answer
        return <DayAnswers key={date} date={date} questions={active} initial={initial} />
      }}
    </Loadable>
  )
}

function DayAnswers({ date, questions, initial }: { date: ISODate; questions: JournalQuestionRow[]; initial: Record<string, boolean> }) {
  const data = useData()
  const [answers, setAnswers] = useState<Record<string, boolean>>(initial)
  const [saving, setSaving] = useState(0)
  const [status, setStatus] = useState<{ ok: boolean; text: string } | null>(null)

  const set = async (q: JournalQuestionRow, a: Answer) => {
    const prev = answers[q.id]
    const next = a === 'none' ? undefined : a === 'yes'
    if (prev === next) return
    // sofort anzeigen, dann speichern; bei Fehler zurücksetzen
    setAnswers((cur) => {
      const copy = { ...cur }
      if (next === undefined) delete copy[q.id]
      else copy[q.id] = next
      return copy
    })
    setSaving((n) => n + 1)
    setStatus(null)
    try {
      await data.setJournalAnswer(date, q.id, next === undefined ? null : next)
      setStatus({ ok: true, text: 'Gespeichert.' })
    } catch (err) {
      setAnswers((cur) => {
        const copy = { ...cur }
        if (prev === undefined) delete copy[q.id]
        else copy[q.id] = prev
        return copy
      })
      setStatus({ ok: false, text: `Nicht gespeichert: ${toDataError(err).message}` })
    } finally {
      setSaving((n) => n - 1)
    }
  }

  const answered = questions.filter((q) => answers[q.id] !== undefined).length
  return (
    <Card
      title={`Eintrag für ${fmtDateLong(date)}`}
      action={<span className="sm num" aria-live="polite">{answered} von {questions.length}</span>}
    >
      <p className="sm journal__intro">
        Antworten zum Verhalten dieses Tages. Sie fließen in die Impacts auf die Recovery am Folgetag ein.
      </p>
      <ul className="journal__list">
        {questions.map((q) => {
          const v: Answer = answers[q.id] === undefined ? 'none' : answers[q.id] ? 'yes' : 'no'
          return (
            <li key={q.id} className="journal__q" data-question={q.key}>
              <div className="journal__qtext">{q.text}</div>
              <div className="journal__seg">
                <Segment<Answer>
                  ariaLabel={`Antwort auf: ${q.text}`} value={v} onChange={(a) => void set(q, a)}
                  options={[
                    { value: 'yes', label: 'Ja' },
                    { value: 'no', label: 'Nein' },
                    { value: 'none', label: 'Keine Angabe' },
                  ]}
                />
              </div>
            </li>
          )
        })}
      </ul>
      <div className="journal__status" role="status" aria-live="polite">
        {saving > 0 ? (
          <span className="sm">Speichern …</span>
        ) : status ? (
          <span className={status.ok ? 'form-ok' : 'form-error'}>{status.text}</span>
        ) : (
          <span className="xs">Änderungen werden sofort gespeichert.</span>
        )}
      </div>
    </Card>
  )
}

// ---------- Fragen verwalten ----------

function ManageCard({ open, onToggle, questions, onChanged }: { open: boolean; onToggle: () => void; questions: JournalQuestionRow[]; onChanged: () => void }) {
  const data = useData()
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const [newText, setNewText] = useState('')
  const [adding, setAdding] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const sorted = sortQuestions(questions)

  useEffect(() => {
    if (open) ref.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [open])

  const run = async (fn: () => Promise<void>, okText: string) => {
    setMsg(null)
    try {
      await fn()
      setMsg({ ok: true, text: okText })
      onChanged()
      return true
    } catch (err) {
      setMsg({ ok: false, text: toDataError(err).message })
      return false
    }
  }

  const onAdd = async (e: FormEvent) => {
    e.preventDefault()
    const text = newText.trim()
    if (!text) return setMsg({ ok: false, text: 'Bitte einen Fragetext eingeben.' })
    if (text.length > 120) return setMsg({ ok: false, text: 'Die Frage darf höchstens 120 Zeichen lang sein.' })
    setAdding(true)
    const sort = sorted.reduce((m, q) => Math.max(m, q.sort), -1) + 1
    const ok = await run(() => data.upsertJournalQuestion({ text, active: true, sort, key: `custom_${Date.now().toString(36)}` }), 'Frage hinzugefügt.')
    if (ok) setNewText('')
    setAdding(false)
  }

  return (
    <div ref={ref}>
      <button
        type="button" className="btn btn--ghost btn--sm btn--block journal__managebtn" aria-expanded={open} aria-controls="journal-manage" onClick={onToggle}
      >
        <Icon name="edit" size={18} /> {open ? 'Verwalten schließen' : 'Fragen verwalten'}
      </button>
      {open ? (
        <Card title="Fragen verwalten" id="journal-manage" className="journal__manage">
          <p className="sm" style={{ marginBottom: 'var(--sp-3)' }}>
            Text ändern (wird beim Verlassen des Feldes oder mit Enter gespeichert), Frage aktivieren oder ausblenden, neue Frage anlegen. Inaktive Fragen erscheinen nicht im Eintrag.
          </p>
          {sorted.length ? (
            <ul className="journal__mlist">
              {sorted.map((q) => (
                <ManageRow key={q.id} q={q} onSaveText={(text) => run(() => data.upsertJournalQuestion({ id: q.id, text }), 'Gespeichert.')}
                  onToggle={() => void run(() => data.upsertJournalQuestion({ id: q.id, active: !q.active }), q.active ? 'Frage ausgeblendet.' : 'Frage aktiviert.')} />
              ))}
            </ul>
          ) : (
            <p className="muted">Noch keine Fragen vorhanden.</p>
          )}
          <form className="journal__add" onSubmit={(e) => void onAdd(e)}>
            <div className="field" style={{ flex: '1 1 auto' }}>
              <label className="field__label" htmlFor="journal-new">Neue Frage</label>
              <input id="journal-new" className="input" type="text" maxLength={120} placeholder="z. B. Meditiert?" value={newText} onChange={(e) => { setNewText(e.target.value); setMsg(null) }} />
            </div>
            <button type="submit" className="btn btn--sm" disabled={adding}><Icon name="plus" size={18} /> Hinzufügen</button>
          </form>
          <div className="journal__status" role="status" aria-live="polite">
            {msg ? <span className={msg.ok ? 'form-ok' : 'form-error'} role={msg.ok ? undefined : 'alert'}>{msg.text}</span> : null}
          </div>
        </Card>
      ) : null}
    </div>
  )
}

function ManageRow({ q, onSaveText, onToggle }: { q: JournalQuestionRow; onSaveText: (text: string) => Promise<boolean>; onToggle: () => void }) {
  const [text, setText] = useState(q.text)
  useEffect(() => setText(q.text), [q.text])
  const commit = async () => {
    const t = text.trim()
    if (t === q.text) return setText(q.text)
    const ok = await onSaveText(t)
    if (!ok) setText(q.text)
  }
  return (
    <li className={`journal__mrow${q.active ? '' : ' is-off'}`}>
      <input
        className="input" type="text" maxLength={120} value={text} aria-label={`Fragetext: ${q.text}`}
        onChange={(e) => setText(e.target.value)} onBlur={() => void commit()}
        onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur() } }}
      />
      <button
        type="button" role="switch" aria-checked={q.active} aria-label={`Frage aktiv: ${q.text}`} className={`journal__switch${q.active ? ' is-on' : ''}`} onClick={onToggle}
      >
        <span className="journal__switch-track" aria-hidden="true"><span className="journal__switch-knob" /></span>
        <span className="journal__switch-text">{q.active ? 'Aktiv' : 'Aus'}</span>
      </button>
    </li>
  )
}

// ---------- Impacts ----------

function ImpactsTab({ questions }: { questions: JournalQuestionRow[] }) {
  const data = useData()
  const q = useAsync(() => data.getJournalImpacts(), [data])
  return (
    <Loadable q={q} skeleton={<SkeletonCard height={300} />}>
      {(impacts) => {
        const byQ = new Map(impacts.map((i) => [i.question_id, i]))
        const items = sortQuestions(questions)
          .filter((qu) => qu.active || byQ.has(qu.id))
          .map((qu) => ({ question: qu, impact: byQ.get(qu.id) }))
        if (!items.length) {
          return <EmptyState title="Noch keine Impacts" icon="journal">Sobald du Fragen aktivierst und einige Tage beantwortest, erscheint hier die Auswertung.</EmptyState>
        }
        const strength = (i: { impact?: JournalImpactRow }) =>
          i.impact && i.impact.category !== 'insufficient' && i.impact.diff !== null ? Math.abs(i.impact.diff) : -1
        const ordered = [...items].sort((a, b) => strength(b) - strength(a))
        return (
          <>
            <p className="sm journal__intro">
              Verglichen wird deine Recovery am Folgetag nach „Ja“ und nach „Nein“ (letzte {impacts[0]?.window_days ?? 90} Tage, mindestens {MIN_PER_GROUP} Tage je Antwort).
              Zusammenhang, kein Beweis.
            </p>
            <div className="grid grid-2 journal__impacts">
              {ordered.map(({ question, impact }) => <ImpactCard key={question.id} question={question} impact={impact} />)}
            </div>
          </>
        )
      }}
    </Loadable>
  )
}

function ImpactCard({ question, impact }: { question: JournalQuestionRow; impact: JournalImpactRow | undefined }) {
  const category = impact?.category ?? 'insufficient'
  const nYes = impact?.n_yes ?? 0
  const nNo = impact?.n_no ?? 0
  const insufficient = category === 'insufficient'
  const color = IMPACT_COLOR[category]
  const diff = impact?.diff ?? null
  const label = insufficient ? `${IMPACT_LABEL.insufficient} (${Math.min(nYes, nNo)}/${MIN_PER_GROUP})` : IMPACT_LABEL[category]
  return (
    <Card
      className="journal__impact" title={question.text}
      action={<Chip color={color}>{label}</Chip>}
    >
      {insufficient || diff === null ? (
        <p className="muted journal__headline">
          Noch zu wenig Daten für eine Aussage: Es braucht mindestens {MIN_PER_GROUP} Tage mit „Ja“ und {MIN_PER_GROUP} mit „Nein“.
        </p>
      ) : (
        <p className="journal__headline" style={{ color }}>
          <strong className="xl num">{fmtSigned(diff, 1)}</strong> <span className="unit">Prozentpunkte</span>{' '}
          <span>Recovery an Folgetagen nach „Ja“</span>
        </p>
      )}
      <div className={`journal__bars${insufficient ? ' is-dim' : ''}`}>
        <ImpactBar label="Nach „Ja“" n={nYes} mean={impact?.mean_yes ?? null} />
        <ImpactBar label="Nach „Nein“" n={nNo} mean={impact?.mean_no ?? null} />
      </div>
      <p className="journal__foot xs">
        {impact ? `Stand: ${fmtDateTime(impact.computed_at)}` : 'Noch nicht ausgewertet'} · Zusammenhang, kein Beweis
      </p>
    </Card>
  )
}

function ImpactBar({ label, n, mean }: { label: string; n: number; mean: number | null }) {
  return (
    <div className="journal__bar">
      <div className="journal__bar-head">
        <span className="sm">{label} <span className="faint">(n = {fmtNum(n)})</span></span>
        <span className="num journal__bar-val">{mean === null ? '–' : fmtPct(mean)}</span>
      </div>
      <div className="journal__track" role="img" aria-label={`${label}: durchschnittliche Recovery ${mean === null ? 'unbekannt' : fmtPct(mean)}`}>
        {mean !== null ? <div className="journal__fill" style={{ width: `${Math.min(100, Math.max(0, mean))}%`, background: recoveryColor(mean) }} /> : null}
      </div>
    </div>
  )
}
