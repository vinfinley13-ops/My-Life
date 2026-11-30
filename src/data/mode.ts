// Auswahl der Datenquelle: Demo-Modus (SPEC 2.3).
// Aktiv, wenn `?demo` in location.search steht, `demo` im Query-Teil des Hashs (#/?demo) oder sessionStorage.demo = "1".

const KEY = 'demo'

function hasDemoParam(query: string): boolean {
  return new URLSearchParams(query.startsWith('?') ? query : `?${query}`).has('demo')
}

export function isDemoRequested(): boolean {
  try {
    if (hasDemoParam(window.location.search)) return true
    const hash = window.location.hash
    const q = hash.indexOf('?')
    if (q >= 0 && hasDemoParam(hash.slice(q))) return true
    return window.sessionStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

/** Demo für diese Browser-Sitzung merken (damit der Modus beim Navigieren/Neuladen erhalten bleibt). */
export function rememberDemo(): void {
  try {
    window.sessionStorage.setItem(KEY, '1')
  } catch {
    /* Speicher nicht verfügbar */
  }
}

/** Demo-Modus verlassen: Merker löschen, URL ohne ?demo, zur Anmeldung, neu laden. */
export function leaveDemo(): void {
  try {
    window.sessionStorage.removeItem(KEY)
  } catch {
    /* ignorieren */
  }
  const { origin, pathname } = window.location
  window.location.replace(`${origin}${pathname}#/login`)
  window.location.reload()
}
