// Navigationsziele (SPEC 6.1).
import type { IconName } from '../components/Icon.tsx'

export interface NavItem {
  to: string
  label: string
  icon: IconName
  /** Pfad-Präfixe, die diesen Eintrag aktiv markieren. */
  match: string[]
}

/** Untere Tab-Leiste (< 1024 px): 5 Einträge. */
export const TABS: NavItem[] = [
  { to: '/', label: 'Heute', icon: 'today', match: ['/', '/recovery', '/strain', '/sleep'] },
  { to: '/trends', label: 'Trends', icon: 'trends', match: ['/trends'] },
  { to: '/coaching', label: 'Coaching', icon: 'coaching', match: ['/coaching'] },
  { to: '/journal', label: 'Journal', icon: 'journal', match: ['/journal'] },
  { to: '/more', label: 'Mehr', icon: 'more', match: ['/more', '/activities', '/health', '/reports', '/events', '/settings'] },
]

/** Seitenleiste (≥ 1024 px): alle 9 Ziele. */
export const SIDEBAR: NavItem[] = [
  { to: '/', label: 'Heute', icon: 'today', match: ['/', '/recovery', '/strain', '/sleep'] },
  { to: '/trends', label: 'Trends', icon: 'trends', match: ['/trends'] },
  { to: '/coaching', label: 'Coaching', icon: 'coaching', match: ['/coaching'] },
  { to: '/journal', label: 'Journal', icon: 'journal', match: ['/journal'] },
  { to: '/activities', label: 'Aktivitäten', icon: 'activities', match: ['/activities'] },
  { to: '/health', label: 'Health & Stress', icon: 'health', match: ['/health'] },
  { to: '/reports', label: 'Berichte', icon: 'reports', match: ['/reports'] },
  { to: '/events', label: 'Ereignisse', icon: 'events', match: ['/events'] },
  { to: '/settings', label: 'Einstellungen', icon: 'settings', match: ['/settings'] },
]

/** Einträge der Seite "Mehr". */
export const MORE_ITEMS: { to: string; label: string; sub: string; icon: IconName }[] = [
  { to: '/activities', label: 'Aktivitäten', sub: 'Training, Zonen und Strain je Einheit', icon: 'activities' },
  { to: '/health', label: 'Health & Stress', sub: 'Normalbereiche und Stress-Monitor', icon: 'health' },
  { to: '/reports', label: 'Berichte', sub: 'Woche und Monat mit Heatmaps', icon: 'reports' },
  { to: '/events', label: 'Ereignisse', sub: 'Klausuren, Wettkämpfe, Reisen, Krankheit', icon: 'events' },
  { to: '/settings', label: 'Einstellungen', sub: 'Profil, Schlaf, Sync-Status', icon: 'settings' },
]

export function isActive(item: NavItem, pathname: string): boolean {
  return item.match.some((m) => (m === '/' ? pathname === '/' : pathname === m || pathname.startsWith(`${m}/`)))
}
