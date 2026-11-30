import { useEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { Icon } from './Icon.tsx'

export interface InfoSheetProps {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
}

/** Modales Info-Fenster (Handy: von unten, Desktop: zentriert). Schließt per Tippen daneben, Esc oder Schließen-Knopf. */
export function InfoSheet({ open, onClose, title, children }: InfoSheetProps) {
  const closeRef = useRef<HTMLButtonElement>(null)
  const returnFocus = useRef<Element | null>(null)
  useEffect(() => {
    if (!open) return
    returnFocus.current = document.activeElement
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    closeRef.current?.focus()
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = prevOverflow
      if (returnFocus.current instanceof HTMLElement) returnFocus.current.focus()
    }
  }, [open, onClose])
  if (!open) return null
  return createPortal(
    <div className="sheet" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className="sheet__panel" role="dialog" aria-modal="true" aria-label={title}>
        <div className="sheet__grab" aria-hidden="true" />
        <div className="sheet__head">
          <h2 className="lg">{title}</h2>
          <button ref={closeRef} type="button" className="iconbtn" onClick={onClose} aria-label="Schließen">
            <Icon name="close" />
          </button>
        </div>
        <div className="sheet__body">{children}</div>
      </div>
    </div>,
    document.body,
  )
}
