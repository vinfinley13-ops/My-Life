// Allgemeine React-Hooks der App.
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { DataError, toDataError } from '../data/DataSource.ts'

export interface AsyncState<T> {
  /** Letzte erfolgreich geladene Daten (bleiben beim Neuladen erhalten, damit nichts flackert). */
  data: T | undefined
  error: DataError | null
  loading: boolean
  /** Erneut laden (z. B. "Erneut versuchen" oder nach dem Speichern). */
  reload: () => void
}

/**
 * Lädt asynchron Daten. `deps` bestimmt, wann neu geladen wird (wie bei useEffect).
 *   const q = useAsync(() => data.getDailyRange(from, to), [data, from, to])
 * Veraltete Antworten werden verworfen.
 */
export function useAsync<T>(fn: () => Promise<T>, deps: readonly unknown[]): AsyncState<T> {
  const [state, setState] = useState<{ data: T | undefined; error: DataError | null; loading: boolean }>({
    data: undefined,
    error: null,
    loading: true,
  })
  const [tick, setTick] = useState(0)
  const fnRef = useRef(fn)
  fnRef.current = fn
  useEffect(() => {
    let cancelled = false
    setState((s) => ({ ...s, loading: true, error: null }))
    fnRef.current().then(
      (d) => {
        if (!cancelled) setState({ data: d, error: null, loading: false })
      },
      (e: unknown) => {
        if (!cancelled) setState((s) => ({ data: s.data, error: toDataError(e), loading: false }))
      },
    )
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { ...state, reload }
}

/** Breite eines Elements in px (ResizeObserver). 0, solange noch nicht gemessen. */
export function useElementWidth<T extends HTMLElement | SVGElement>(): [RefObject<T | null>, number] {
  const ref = useRef<T | null>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    setWidth(Math.round(el.getBoundingClientRect().width))
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver((entries) => {
      const w = Math.round(entries[0].contentRect.width)
      setWidth((prev) => (prev === w ? prev : w))
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, width]
}

/** true, wenn die Media-Query zutrifft, z. B. useMediaQuery('(min-width: 1024px)'). */
export function useMediaQuery(query: string): boolean {
  const [match, setMatch] = useState(() => (typeof window !== 'undefined' ? window.matchMedia(query).matches : false))
  useEffect(() => {
    const mq = window.matchMedia(query)
    const on = () => setMatch(mq.matches)
    on()
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [query])
  return match
}

/** Aktuelle Zeit in ms, aktualisiert alle `everyMs` (Standard 60 s) – für relative Zeitangaben. */
export function useNow(everyMs = 60000): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), everyMs)
    return () => window.clearInterval(id)
  }, [everyMs])
  return now
}
