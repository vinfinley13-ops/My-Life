import { useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../app/AuthContext.tsx'
import { Banner } from '../components/Banner.tsx'
import { Logo } from '../components/Icon.tsx'
import { useDataContext } from '../data/DataContext.tsx'
import { toDataError } from '../data/DataSource.ts'

/** Anmeldung (SPEC 6.3). Ohne Supabase-Konfiguration: "Konfiguration fehlt" und nur der Demo-Schalter. */
export default function Login() {
  const { session, signIn } = useAuth()
  const { configMissing, enterDemo } = useDataContext()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (session) return <Navigate to="/" replace />

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      await signIn(email, password)
    } catch (err) {
      setError(toDataError(err).message)
      setBusy(false)
    }
  }

  return (
    <div className="login">
      <div className="login__card">
        <div className="login__brand">
          <div className="login__logo"><Logo size={76} /></div>
          <h1 className="login__title">Puls</h1>
          <p className="login__tag">Recovery, Strain und Schlaf – aus deinen Garmin-Daten.</p>
        </div>

        {configMissing ? (
          <Banner tone="warn" title="Konfiguration fehlt">
            Supabase-URL und Anon-Key sind nicht gesetzt (VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY). Du kannst die Demo ansehen.
          </Banner>
        ) : (
          <form className="login__form" onSubmit={submit} noValidate={false}>
            <div className="field">
              <label className="field__label" htmlFor="login-email">E-Mail</label>
              <input
                id="login-email" className="input" type="email" inputMode="email" autoComplete="username"
                autoCapitalize="none" spellCheck={false} required value={email} onChange={(e) => setEmail(e.target.value)}
                aria-invalid={error ? true : undefined}
              />
            </div>
            <div className="field">
              <label className="field__label" htmlFor="login-password">Passwort</label>
              <input
                id="login-password" className="input" type="password" autoComplete="current-password" required
                value={password} onChange={(e) => setPassword(e.target.value)} aria-invalid={error ? true : undefined}
              />
            </div>
            {error ? <p className="form-error" role="alert">{error}</p> : null}
            <button type="submit" className="btn btn--block" disabled={busy || !email || !password}>
              {busy ? 'Anmelden …' : 'Anmelden'}
            </button>
          </form>
        )}

        <div className="login__or">oder</div>
        <button type="button" className="btn btn--ghost btn--block" onClick={enterDemo}>Demo ansehen</button>
        <p className="login__foot">Kein Konto? Registrierung ist deaktiviert – privates Projekt.</p>
      </div>
    </div>
  )
}
