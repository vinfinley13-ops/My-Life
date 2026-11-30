import type { ReactNode, SVGProps } from 'react'
import type { EventType } from '../types/db.ts'

export type IconName =
  | 'today' | 'trends' | 'coaching' | 'journal' | 'more' | 'activities' | 'health' | 'reports' | 'events' | 'settings'
  | 'chevron-right' | 'chevron-left' | 'chevron-down' | 'arrow-left' | 'close' | 'check' | 'alert' | 'info'
  | 'download' | 'refresh' | 'plus' | 'logout' | 'bed' | 'flame' | 'moon' | 'run' | 'dumbbell' | 'ball' | 'bolt'
  | 'exam' | 'competition' | 'travel' | 'illness' | 'other' | 'edit' | 'trash' | 'arrow-up' | 'arrow-down'

const PATHS: Record<IconName, ReactNode> = {
  today: (<><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="4" /></>),
  trends: (<><path d="M3 17l6-6 4 4 8-9" /><path d="M15 6h6v6" /></>),
  coaching: <path d="M13 2L4.5 13.5H11L10 22l8.5-11.5H12z" />,
  journal: (<><path d="M6 3h11a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6z" /><path d="M9 8h6M9 12h6M9 16h4" /></>),
  more: (<><circle cx="5" cy="12" r="1.4" fill="currentColor" stroke="none" /><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none" /><circle cx="19" cy="12" r="1.4" fill="currentColor" stroke="none" /></>),
  activities: <path d="M3 12h4l2.5-6 4 12 2.5-6H21" />,
  health: <path d="M12 20.5s-8-4.9-8-10.7A4.4 4.4 0 0 1 12 7a4.4 4.4 0 0 1 8 2.8c0 5.8-8 10.7-8 10.7z" />,
  reports: <path d="M5 20V11M12 20V4M19 20v-6" />,
  events: (<><rect x="3.5" y="5" width="17" height="15.5" rx="2.5" /><path d="M3.5 10h17M8 3v4M16 3v4" /></>),
  settings: (<><path d="M4 7h9M18 7h2M4 17h2M11 17h9" /><circle cx="15.5" cy="7" r="2.5" /><circle cx="8.5" cy="17" r="2.5" /></>),
  'chevron-right': <path d="M9 6l6 6-6 6" />,
  'chevron-left': <path d="M15 6l-6 6 6 6" />,
  'chevron-down': <path d="M6 9l6 6 6-6" />,
  'arrow-left': <path d="M19 12H5M11 6l-6 6 6 6" />,
  close: <path d="M6 6l12 12M18 6L6 18" />,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  alert: (<><circle cx="12" cy="12" r="9" /><path d="M12 7.5v5.5" /><circle cx="12" cy="16.5" r="0.6" fill="currentColor" /></>),
  info: (<><circle cx="12" cy="12" r="9" /><path d="M12 11v5.5" /><circle cx="12" cy="7.8" r="0.6" fill="currentColor" /></>),
  download: <path d="M12 4v11M7 11l5 5 5-5M5 20h14" />,
  refresh: <path d="M20 11a8 8 0 0 0-14.5-3.5M4 4v4.5h4.5M4 13a8 8 0 0 0 14.5 3.5M20 20v-4.5h-4.5" />,
  plus: <path d="M12 5v14M5 12h14" />,
  logout: <path d="M9 4H5.5A1.5 1.5 0 0 0 4 5.5v13A1.5 1.5 0 0 0 5.5 20H9M16 8l4 4-4 4M20 12H9" />,
  bed: <path d="M3 18V7M3 14h18v4M21 14v-2a3 3 0 0 0-3-3h-7v5M7.5 11.5a1.5 1.5 0 1 0 0-.01" />,
  flame: <path d="M12 3c1 3.5 5 5.5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 2.5 1.5 2.5C10 9 10.5 5.5 12 3z" />,
  moon: <path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z" />,
  run: (<><circle cx="14.5" cy="4.5" r="1.8" /><path d="M7 21l3-5.5 3 1.5 1.5-4.5-3.5-2.5-2.5 3M13 11l3 1.5 2.5-1.5M10.5 8l2.5 3" /></>),
  dumbbell: <path d="M6.5 7v10M17.5 7v10M3.5 9.5v5M20.5 9.5v5M6.5 12h11" />,
  ball: (<><circle cx="12" cy="12" r="9" /><path d="M12 8l3.5 2.5-1.3 4H9.8l-1.3-4zM12 8V3M15.5 10.5l4.5-1.5M14.2 14.5l2.5 4M9.8 14.5l-2.5 4M8.5 10.5L4 9" /></>),
  bolt: <path d="M13 2L4.5 13.5H11L10 22l8.5-11.5H12z" />,
  exam: <path d="M4 20l1-4.5L16.5 4a1.8 1.8 0 0 1 2.5 0l1 1a1.8 1.8 0 0 1 0 2.5L8.5 19zM14.5 6l3.5 3.5" />,
  competition: <path d="M8 4h8v5.5a4 4 0 0 1-8 0zM8 6H5.5a2.5 2.5 0 0 0 2.8 4M16 6h2.5a2.5 2.5 0 0 1-2.8 4M12 13.5V17M8.5 20.5h7M10 17h4" />,
  travel: <path d="M21 3L10 14M21 3l-6.5 18-4-7-7-4z" />,
  illness: (<><circle cx="12" cy="12" r="9" /><path d="M12 8v8M8 12h8" /></>),
  other: <path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9L3.5 9.7l5.9-.8z" />,
  edit: <path d="M4 20l1-4.5L16.5 4a1.8 1.8 0 0 1 2.5 0l1 1a1.8 1.8 0 0 1 0 2.5L8.5 19z" />,
  trash: <path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l.8 12.5h9.4L17.5 7M10 11v5M14 11v5" />,
  'arrow-up': <path d="M12 19V5M6 11l6-6 6 6" />,
  'arrow-down': <path d="M12 5v14M6 13l6 6 6-6" />,
}

interface IconProps extends Omit<SVGProps<SVGSVGElement>, 'name'> {
  name: IconName
  size?: number | string
}

/** Strich-Icon (24 × 24), erbt die Farbe per currentColor. */
export function Icon({ name, size, ...rest }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...rest}
    >
      {PATHS[name]}
    </svg>
  )
}

/** Symbolpfade für Ereignistypen (auch für SVG-Diagramme: <g> ohne eigenes <svg>). */
export function eventIconNodes(type: EventType): ReactNode {
  return PATHS[type]
}

export function EventTypeIcon({ type, size = 18 }: { type: EventType; size?: number }) {
  return <Icon name={type} size={size} />
}

/** Marken-Logo: drei Ringe wie das App-Icon. */
export function Logo({ size = 32 }: { size?: number }) {
  return (
    <svg viewBox="0 0 512 512" width={size} height={size} aria-hidden="true" focusable="false">
      <rect width="512" height="512" rx="112" fill="#080A0D" />
      <g fill="none" strokeWidth="28" transform="rotate(-90 256 256)">
        <circle cx="256" cy="256" r="181" stroke="#1F2329" />
        <circle cx="256" cy="256" r="128.5" stroke="#1F2329" />
        <circle cx="256" cy="256" r="75.5" stroke="#1F2329" />
        <circle cx="256" cy="256" r="181" stroke="#2E8BFF" strokeDasharray="887 1137" />
        <circle cx="256" cy="256" r="128.5" stroke="#1FD67A" strokeDasharray="541 807" />
        <circle cx="256" cy="256" r="75.5" stroke="#8B7BFF" strokeDasharray="259 474" />
      </g>
    </svg>
  )
}
