import { useEffect, useState, type FormEvent } from 'react'
import { useLocation } from 'react-router-dom'
import { useAuth } from '../app/AuthContext.tsx'
import { useSettings } from '../app/SettingsContext.tsx'
import { useSyncStatus } from '../app/StatusContext.tsx'
import { Card } from '../components/Card.tsx'
import { Chip, type ChipTone } from '../components/Chip.tsx'
import { ErrorCard, SkeletonCard } from '../components/EmptyState.tsx'
import { Icon } from '../components/Icon.tsx'
import { PageHeader } from '../components/PageHeader.tsx'
import { ScoringInfoSheet } from '../components/ScoringInfo.tsx'
import { Segment } from '../components/Segment.tsx'
import { useDataContext } from '../data/DataContext.tsx'
import { toDataError } from '../data/DataSource.ts'
import { leaveDemo } from '../data/mode.ts'
import { diffDays, isISODate, timeOfDayToMinutes, todayISO } from '../lib/dates.ts'
import { fmtAgo, fmtDateNumeric, fmtDateTime, fmtDuration } from '../lib/format.ts'
import { SLEEP_GOALS } from '../lib/sleepPlanner.ts'
import type { SettingsRow, SyncRunRow, SyncStatus } from '../types/db.ts'

const NEED_OPTIONS = Array.from({ length: 17 }, (_, i) => 360 + i * 15) // 6:00 … 10:00

const STATUS_LABEL: Record<SyncStatus, string> = {
  running: 'Läuft',
  success: 'Erfolgreich',
  partial: 'Teilweise',
  auth_error: 'Key ungültig',
  rate_limited: 'Rate-Limit',
  failed: 'Fehlgeschlagen',
}
const STATUS_TONE: Record<SyncStatus, ChipTone> = {
  running: 'info',
  success: 'ok',
  partial: 'neutral',
  auth_error: 'alert',
  rate_limited: 'neutral',
  failed: 'alert',
}

interface Draft {
  age: string
  sex: 'male' | 'female'
  maxHr: string
  need: number
  wakeWd: string
  wakeWe: string
  goal: 70 | 85 | 100
  baseline: 14 | 30
  keyExpires: string
}
const hhmm = (t: string | undefined, fallback: string): string => (t ? t.slice(0, 5) : fallback)

function toDraft(s: SettingsRow | null): Draft {
  return {
    age: s?.age != null ? String(s.age) : '',
    sex: s?.sex ?? 'male',
    maxHr: s?.max_hr != null ? String(s.max_hr) : '',
    need: s?.base_sleep_need_min ?? 480,
    wakeWd: hhmm(s?.wake_time_weekday, '06:30'),
    wakeWe: hhmm(s?.wake_time_weekend, '08:30'),
    goal: s?.sleep_goal_pct ?? 100,
    baseline: s?.baseline_window_days ?? 14,
    keyExpires: s?.garmin_key_expires_on ?? '',
  }
}

function validate(d: Draft): string | null {
  if (d.age !== '' && !(Number.isInteger(Number(d.age)) && Number(d.age) >= 10 && Number(d.age) <= 100)) return 'Alter: bitte eine Zahl von 10 bis 100 eingeben.'
  if (d.maxHr !== '' && !(Number.isInteger(Number(d.maxHr)) && Number(d.maxHr) >= 120 && Number(d.maxHr) <= 230)) return 'Maximale Herzfrequenz: bitte 120 bis 230 eingeben oder leer lassen.'
  if (!Number.isFinite(timeOfDayToMinutes(d.wakeWd)) || !Number.isFinite(timeOfDayToMinutes(d.wakeWe))) return 'Bitte gültige Weckzeiten eingeben.'
  if (d.keyExpires !== '' && !isISODate(d.keyExpires)) return 'Ablaufdatum: bitte ein gültiges Datum wählen.'
  return null
}

/** Einstellungen (SPEC 6.3): Profil, Schlaf, Garmin-Key mit Restlaufzeit, Sync-Status, Probe-Download, Konto. */
export default function Settings() {
  const { settings, loading, error, reload, save } = useSettings()
  const { runs, syncState, loaded: statusLoaded } = useSyncStatus()
  const { source } = useDataContext()
  const { session, signOut } = useAuth()
  const { hash } = useLocation()

  const [draft, setDraft] = useState<Draft>(() => toDraft(settings))
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const [probeMsg, setProbeMsg] = useState<string | null>(null)
  const [infoOpen, setInfoOpen] = useState(false)

  useEffect(() => {
    if (!dirty) setDraft(toDraft(settings))
  }, [settings, dirty])

  // Sprungmarken (#garmin-key, #sync) aus den Bannern
  useEffect(() => {
    const id = hash.replace('#', '')
    if (!id) return
    const t = window.setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60)
    return () => window.clearTimeout(t)
  }, [hash, settings])

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => {
    setDraft((d) => ({ ...d, [k]: v }))
    setDirty(true)
    setMsg(null)
  }

  const onSave = async (e: FormEvent) => {
    e.preventDefault()
    const problem = validate(draft)
    if (problem) return setMsg({ ok: false, text: problem })
    setSaving(true)
    try {
      await save({
        age: draft.age === '' ? null : Number(draft.age),
        sex: draft.sex,
        max_hr: draft.maxHr === '' ? null : Number(draft.maxHr),
        base_sleep_need_min: draft.need,
        wake_time_weekday: `${draft.wakeWd}:00`,
        wake_time_weekend: `${draft.wakeWe}:00`,
        sleep_goal_pct: draft.goal,
        baseline_window_days: draft.baseline,
        garmin_key_expires_on: draft.keyExpires === '' ? null : draft.keyExpires,
      })
      setDirty(false)
      setMsg({ ok: true, text: 'Gespeichert.' })
    } catch (err) {
      setMsg({ ok: false, text: toDataError(err).message })
    } finally {
      setSaving(false)
    }
  }

  const downloadProbe = async () => {
    setProbeMsg(null)
    try {
      const probe = await source.getLatestProbe()
      if (!probe) return setProbeMsg("Noch keine Probe-Datei vorhanden. In GitHub Actions 'Sync' mit Modus 'probe' starten.")
      const body = JSON.stringify({ for_date: probe.for_date, created_at: probe.created_at, payload: probe.payload }, null, 2)
      const url = URL.createObjectURL(new Blob([body], { type: 'application/json' }))
      const a = document.createElement('a')
      a.href = url
      a.download = `puls-probe-${probe.for_date}.json`
      document.body.appendChild(a)
      a.click()
      a.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      setProbeMsg(`Probe vom ${fmtDateNumeric(probe.for_date)} heruntergeladen.`)
    } catch (err) {
      setProbeMsg(toDataError(err).message)
    }
  }

  const doSignOut = async () => {
    if (source.isDemo) leaveDemo()
    else await signOut()
  }

  const keyDays = draft.keyExpires && isISODate(draft.keyExpires) ? diffDays(todayISO(), draft.keyExpires) : null
  const latest: SyncRunRow | undefined = runs[0]
  const warnings = latest?.parse_warnings ?? []
  const failed = Object.entries(latest?.endpoints_failed ?? {})
  const disabled = Object.entries(syncState?.disabled_endpoints ?? {})

  return (
    <div className="settings">
      <PageHeader title="Einstellungen" subtitle={session?.email} />

      {error && !settings ? <ErrorCard error={error} onRetry={() => void reload()} /> : null}
      {loading && !settings && !error ? <SkeletonCard height={260} /> : null}
      {!loading && !error && !settings ? (
        <Card><p className="muted">Noch keine Einstellungen gespeichert – der erste Sync legt sie an. Du kannst sie hier trotzdem ausfüllen und speichern.</p></Card>
      ) : null}

      <form className="stack" onSubmit={onSave} aria-label="Einstellungen">
        <div className="grid grid-2" style={{ alignItems: 'start' }}>
          <Card title="Profil">
            <div className="form-grid">
              <div className="field">
                <label className="field__label" htmlFor="s-age">Alter</label>
                <input id="s-age" className="input" type="number" inputMode="numeric" min={10} max={100} value={draft.age} onChange={(e) => set('age', e.target.value)} placeholder="Jahre" />
              </div>
              <div className="field">
                <span className="field__label" id="s-sex-l">Geschlecht (für die Strain-Berechnung)</span>
                <Segment
                  ariaLabel="Geschlecht" value={draft.sex} onChange={(v) => set('sex', v)}
                  options={[{ value: 'male', label: 'Männlich' }, { value: 'female', label: 'Weiblich' }]}
                />
              </div>
              <div className="field">
                <label className="field__label" htmlFor="s-maxhr">Maximale Herzfrequenz</label>
                <input id="s-maxhr" className="input" type="number" inputMode="numeric" min={120} max={230} value={draft.maxHr} onChange={(e) => set('maxHr', e.target.value)} placeholder="automatisch" />
                <span className="field__hint">Leer = automatisch (aus dem Alter geschätzt).</span>
              </div>
            </div>
          </Card>

          <Card title="Schlaf">
            <div className="form-grid">
              <div className="field">
                <label className="field__label" htmlFor="s-need">Grundschlafbedarf</label>
                <select id="s-need" className="select" value={draft.need} onChange={(e) => set('need', Number(e.target.value))}>
                  {NEED_OPTIONS.map((m) => <option key={m} value={m}>{fmtDuration(m)}</option>)}
                </select>
              </div>
              <div className="form-grid form-grid--2">
                <div className="field">
                  <label className="field__label" htmlFor="s-wd">Weckzeit Werktag</label>
                  <input id="s-wd" className="input" type="time" value={draft.wakeWd} onChange={(e) => set('wakeWd', e.target.value)} />
                </div>
                <div className="field">
                  <label className="field__label" htmlFor="s-we">Weckzeit Wochenende</label>
                  <input id="s-we" className="input" type="time" value={draft.wakeWe} onChange={(e) => set('wakeWe', e.target.value)} />
                </div>
              </div>
              <div className="field">
                <span className="field__label">Schlafziel</span>
                <Segment
                  ariaLabel="Schlafziel" value={draft.goal} onChange={(v) => set('goal', v)}
                  options={SLEEP_GOALS.map((g) => ({ value: g.pct, label: `${g.pct} %`, ariaLabel: `${g.pct} Prozent, ${g.label}` }))}
                />
                <span className="field__hint">{SLEEP_GOALS.find((g) => g.pct === draft.goal)?.label} – {SLEEP_GOALS.find((g) => g.pct === draft.goal)?.hint}</span>
              </div>
              <div className="field">
                <span className="field__label">Baseline-Fenster</span>
                <Segment
                  ariaLabel="Baseline-Fenster" value={draft.baseline} onChange={(v) => set('baseline', v)}
                  options={[{ value: 14, label: '14 Tage' }, { value: 30, label: '30 Tage' }]}
                />
              </div>
            </div>
          </Card>
        </div>

        <Card title="Garmin-Key" id="garmin-key">
          <div className="field">
            <label className="field__label" htmlFor="s-key">Ablaufdatum des Personal-API-Keys</label>
            <input id="s-key" className="input" type="date" value={draft.keyExpires} onChange={(e) => set('keyExpires', e.target.value)} />
            {keyDays === null ? (
              <span className="field__hint" style={{ color: 'var(--rec-yellow)' }}>Ablaufdatum eintragen – dann warnt die App 14 Tage vorher.</span>
            ) : (
              <span className="field__hint" style={{ color: keyDays < 0 ? 'var(--alert)' : keyDays <= 14 ? 'var(--rec-yellow)' : 'var(--text-2)' }}>
                {keyDays < 0 ? `Abgelaufen seit ${-keyDays} ${-keyDays === 1 ? 'Tag' : 'Tagen'}` : keyDays === 0 ? 'Läuft heute ab' : `noch ${keyDays} ${keyDays === 1 ? 'Tag' : 'Tage'}`}
              </span>
            )}
          </div>
          <details className="fold" style={{ marginTop: 'var(--sp-3)' }}>
            <summary>Key erneuern – Anleitung <Icon name="chevron-down" /></summary>
            <ol className="steps">
              <li>connect.garmin.com/app/settings/personalApiToken öffnen und einen neuen Key erzeugen (Laufzeit 1 Jahr). Der Key wird nur einmal angezeigt.</li>
              <li>In GitHub: Repository → Settings → Secrets and variables → Actions → Secret <span className="mono">GARMIN_PERSONAL_API_KEY</span> ersetzen.</li>
              <li>Hier das neue Ablaufdatum eintragen und speichern.</li>
              <li>In GitHub Actions „Sync“ mit Modus <span className="mono">check</span> starten.</li>
            </ol>
          </details>
        </Card>

        <p className="sm">
          Änderungen an Alter, Geschlecht, Max-HF und Baseline wirken ab dem nächsten Sync für neue Tage. Für alte Tage in GitHub Actions
          „Sync“ mit Modus „rescore“ starten.
        </p>
        <div className="row" style={{ flexWrap: 'wrap' }}>
          <button type="submit" className="btn" disabled={saving || (!dirty && !!settings)}>{saving ? 'Speichern …' : 'Speichern'}</button>
          {msg ? <span className={msg.ok ? 'form-ok' : 'form-error'} role={msg.ok ? 'status' : 'alert'}>{msg.text}</span> : null}
        </div>
      </form>

      <Card title="Sync-Status" id="sync">
        {!statusLoaded ? (
          <SkeletonCard height={120} />
        ) : (
          <>
            <div className="kv"><span>Letzter erfolgreicher Sync</span><span>{syncState?.last_success_at ? `${fmtAgo(syncState.last_success_at)} (${fmtDateTime(syncState.last_success_at)})` : 'noch keiner'}</span></div>
            <div className="kv">
              <span>Historie</span>
              <span>
                {syncState?.backfill_oldest_date
                  ? `ab ${fmtDateNumeric(syncState.backfill_oldest_date)} geladen${syncState.backfill_complete ? ' (vollständig)' : ' (läuft noch)'}`
                  : '–'}
              </span>
            </div>
            {latest && (latest.status === 'rate_limited' || latest.status === 'partial') ? (
              <p className="sm" style={{ margin: 'var(--sp-2) 0', padding: 'var(--sp-2) var(--sp-3)', background: 'var(--surface-2)', borderRadius: 'var(--radius-sm)' }}>
                Letzter Lauf: {latest.status === 'partial' ? 'teilweise erfolgreich' : 'vom Rate-Limit gestoppt (Fortsetzung im nächsten Lauf)'}.
              </p>
            ) : null}
            {failed.length ? (
              <div style={{ marginTop: 'var(--sp-2)' }}>
                <div className="label">Fehlgeschlagene Endpunkte (letzter Lauf)</div>
                <ul className="steps" style={{ marginTop: 6 }}>
                  {failed.map(([ep, why]) => <li key={ep}><span className="mono">{ep}</span>: {why}</li>)}
                </ul>
              </div>
            ) : null}
            {disabled.length ? (
              <div style={{ marginTop: 'var(--sp-2)' }}>
                <div className="label">Deaktivierte Endpunkte</div>
                <ul className="steps" style={{ marginTop: 6 }}>
                  {disabled.map(([ep, why]) => <li key={ep}><span className="mono">{ep}</span>: {why}</li>)}
                </ul>
              </div>
            ) : null}
            <details className="fold">
              <summary>Parser-Warnungen ({warnings.reduce((n, w) => n + w.count, 0)}) <Icon name="chevron-down" /></summary>
              <div className="fold__body">
                {warnings.length ? warnings.map((w, i) => <div key={i}><span className="mono">{w.endpoint}.{w.field}</span> – {w.count}×</div>) : <span>Keine Warnungen im letzten Lauf.</span>}
              </div>
            </details>
            <div className="label" style={{ margin: 'var(--sp-4) 0 var(--sp-1)' }}>Letzte {runs.length} Läufe</div>
            {runs.length ? (
              <div className="runs">
                {runs.map((r) => (
                  <div key={r.id} className="run">
                    <span className="run__when">{fmtDateTime(r.started_at)}</span>
                    <Chip tone={STATUS_TONE[r.status]}>{STATUS_LABEL[r.status]}</Chip>
                    <span className="run__meta">{r.days_fetched} T · {r.garmin_requests} Anfr.</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="muted sm">Noch keine Läufe verzeichnet.</p>
            )}
          </>
        )}
        <div className="stack-sm" style={{ marginTop: 'var(--sp-4)' }}>
          <button type="button" className="btn btn--secondary btn--sm" onClick={() => void downloadProbe()}>
            <Icon name="download" size={18} /> Probe-Datei herunterladen
          </button>
          {probeMsg ? <span className="sm" role="status">{probeMsg}</span> : null}
        </div>
      </Card>

      <Card title="Konto & Info">
        <div className="kv"><span>Angemeldet als</span><span>{session?.email ?? '–'}</span></div>
        <div className="kv"><span>App-Version</span><span>{__APP_VERSION__}</span></div>
        <div className="row-wrap" style={{ marginTop: 'var(--sp-3)' }}>
          <button type="button" className="btn btn--ghost btn--sm" onClick={() => setInfoOpen(true)}>Wie wird gerechnet?</button>
          <button type="button" className="btn btn--danger btn--sm" onClick={() => void doSignOut()}>
            <Icon name="logout" size={18} /> {source.isDemo ? 'Demo beenden' : 'Abmelden'}
          </button>
        </div>
      </Card>
      <ScoringInfoSheet open={infoOpen} onClose={() => setInfoOpen(false)} />
    </div>
  )
}

