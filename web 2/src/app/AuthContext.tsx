// Sitzung (Login) der App. Im Demo-Modus gilt immer eine Demo-Sitzung.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useData } from '../data/DataContext.tsx'

export interface Session {
  email: string
}
interface AuthValue {
  /** undefined = wird geprüft, null = nicht angemeldet. */
  session: Session | null | undefined
  signIn: (email: string, password: string) => Promise<void>
  signOut: () => Promise<void>
}
const Ctx = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const source = useData()
  const [session, setSession] = useState<Session | null | undefined>(undefined)

  useEffect(() => {
    let cancelled = false
    setSession(undefined)
    source.getSession().then(
      (s) => { if (!cancelled) setSession(s) },
      () => { if (!cancelled) setSession(null) },
    )
    return () => { cancelled = true }
  }, [source])

  const signIn = useCallback(
    async (email: string, password: string) => {
      await source.signIn(email, password)
      setSession(await source.getSession())
    },
    [source],
  )
  const signOut = useCallback(async () => {
    await source.signOut()
    setSession(null)
  }, [source])

  const value = useMemo(() => ({ session, signIn, signOut }), [session, signIn, signOut])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth(): AuthValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth() außerhalb von <AuthProvider>')
  return v
}
