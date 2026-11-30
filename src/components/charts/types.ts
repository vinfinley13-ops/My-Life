import type { ISODate } from '../../types/db.ts'

/** x-Wert: Kalendertag (ISO-String) oder Zahl (z. B. Stunden 0–24 bei Tagesverläufen, Index bei Kategorien). */
export type XVal = number | ISODate

export interface ChartPoint {
  x: XVal
  /** null = Lücke (unterbricht Linien, kein Balken). */
  y: number | null
  /** Eigene Farbe dieses Punktes/Balkens (CSS-Farbe/Variable). */
  color?: string
}

/** Horizontales Farbband im Wertebereich [from, to] (y-Einheiten). */
export interface Band {
  from: number
  to: number
  color: string
  /** Deckkraft 0–1 (Standard 0,1). */
  opacity?: number
}

export interface TooltipRow {
  label?: string
  value: string
  color?: string
}
export interface Anchor {
  /** Pixel-x im Diagramm. */
  x: number
  /** Pixel-y des Datenpunkts (für den Marker); fehlt bei Balken-/Korridor-Anker. */
  y?: number
  title: string
  rows: TooltipRow[]
}

export type XKind = 'date' | 'linear' | 'category'

/** Geometrie des Diagramms in Pixeln (vom ChartFrame berechnet). */
export interface Geo {
  width: number
  height: number
  left: number
  right: number
  top: number
  bottom: number
  plotW: number
  plotH: number
  kind: XKind
  /** Anzahl Tage/Kategorien (nur date/category), sonst 0. */
  nBins: number
  /** Breite eines Tages/einer Kategorie in px (nur date/category), sonst 0. */
  binW: number
  /** x-Wert → Pixel (bei Tagen/Kategorien: Mitte des Tages bzw. der Kategorie). */
  x: (v: XVal) => number
  /** y-Wert → Pixel. */
  y: (v: number) => number
}

/** Gemeinsame Props aller zeitbasierten Diagramme (SPEC 6.4). */
export interface ChartBase {
  /** [von, bis] einschließlich. ISO-Daten → Tagesachse; Zahlen → lineare Achse (z. B. [0, 24]). */
  xDomain?: [XVal, XVal]
  /** Wertebereich der y-Achse; Standard: aus den Daten. */
  yDomain?: [number, number]
  /** Höhe in px (Standard je Diagramm 160–200). */
  height?: number
  /** Farbbänder im Hintergrund, z. B. RECOVERY_BANDS aus lib/zones.ts. */
  bands?: Band[]
  /** Ereignis-Marker (nur bei Tagesachse): gestrichelte Linie bzw. Band, Tippen zeigt das Label. */
  events?: import('../../types/db.ts').EventRow[]
  /** Eigene y-Ticks. */
  yTicks?: number[]
  /** Eigene x-Ticks. */
  xTicks?: XVal[]
  formatX?: (x: XVal) => string
  formatY?: (y: number) => string
  /** Beschreibung für Screenreader. */
  ariaLabel?: string
}
