import { useRef, type KeyboardEvent, type ReactNode } from 'react'

export interface SegmentOption<T extends string | number> {
  value: T
  label: ReactNode
  /** Beschriftung für Screenreader, falls `label` kein Text ist. */
  ariaLabel?: string
}
export interface SegmentProps<T extends string | number> {
  options: readonly SegmentOption<T>[]
  value: T
  onChange: (value: T) => void
  /** Pflicht: Beschreibung der Gruppe für Screenreader, z. B. "Zeitraum". */
  ariaLabel: string
  size?: 'md' | 'sm'
  /** Über volle Breite strecken (Standard: ja). */
  fullWidth?: boolean
}

/** Umschalter (Segmented Control) mit Pfeiltasten-Bedienung, Touchfläche ≥ 44 px. */
export function Segment<T extends string | number>({ options, value, onChange, ariaLabel, size = 'md', fullWidth = true }: SegmentProps<T>) {
  const refs = useRef<(HTMLButtonElement | null)[]>([])
  const onKey = (e: KeyboardEvent, idx: number) => {
    let next = -1
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = (idx + 1) % options.length
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = (idx - 1 + options.length) % options.length
    if (next >= 0) {
      e.preventDefault()
      onChange(options[next].value)
      refs.current[next]?.focus()
    }
  }
  return (
    <div className={`segment segment--${size}${fullWidth ? ' segment--full' : ''}`} role="radiogroup" aria-label={ariaLabel}>
      {options.map((o, i) => {
        const on = o.value === value
        return (
          <button
            key={String(o.value)}
            ref={(el) => { refs.current[i] = el }}
            type="button"
            role="radio"
            aria-checked={on}
            aria-label={o.ariaLabel}
            tabIndex={on ? 0 : -1}
            className={`segment__item${on ? ' is-on' : ''}`}
            onClick={() => onChange(o.value)}
            onKeyDown={(e) => onKey(e, i)}
          >
            {o.label}
          </button>
        )
      })}
    </div>
  )
}
