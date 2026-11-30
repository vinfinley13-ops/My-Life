import { useState, type ReactNode } from 'react'
import { InfoSheet } from './InfoSheet.tsx'

export type ScoringTopic = 'all' | 'recovery' | 'strain' | 'sleep' | 'stress'

const SECTIONS: { key: Exclude<ScoringTopic, 'all'>; title: string; body: ReactNode }[] = [
  {
    key: 'recovery',
    title: 'Recovery (1–99 %)',
    body: (
      <>
        <p>
          Recovery vergleicht deine Werte dieser Nacht mit deiner persönlichen Baseline der letzten 14 (oder 30) Tage:
          HRV (größtes Gewicht, logarithmiert), Ruhepuls (niedriger ist besser), Schlafleistung und mit kleinem
          Gewicht die Atemfrequenz. Die gewichtete Abweichung (z-Wert) wird auf eine S-Kurve von 1 bis 99 abgebildet.
        </p>
        <p>Farben: Rot 1–33, Gelb 34–66, Grün 67–99. Fehlt ein Wert, wird mit den übrigen gerechnet.</p>
      </>
    ),
  },
  {
    key: 'strain',
    title: 'Strain (0–21)',
    body: (
      <>
        <p>
          Strain beruht auf deinem Herzfrequenzverlauf des Tages. Jede Messung zählt nur ab 25 % der Herzfrequenzreserve
          und wird exponentiell nach Intensität gewichtet (Banister-TRIMP). Die Summe wird logarithmisch auf 0 bis 21
          abgebildet – die ersten Punkte sind leicht, die letzten sehr schwer zu erreichen.
        </p>
        <p>Zonen: Leicht 0–9, Moderat 10–13, Hoch 14–17, All Out 18–21. Ohne Herzfrequenzverlauf wird aus den Aktivitäten geschätzt.</p>
      </>
    ),
  },
  {
    key: 'sleep',
    title: 'Schlafleistung',
    body: (
      <>
        <p>
          Schlafleistung = geschlafene Zeit geteilt durch deinen Schlafbedarf (höchstens 100 %). Der Bedarf besteht aus
          Grundbedarf (Einstellungen) plus Zuschlag für die Belastung des Vortags (bis 45 Min.) plus Schlafschuld der
          letzten drei Nächte (bis 90 Min.) minus Mittagsschlaf (bis 60 Min.).
        </p>
        <p>
          Effizienz = geschlafen / Zeit im Bett. Konsistenz = wie ähnlich Bett- und Aufwachzeiten über 4 Nächte sind.
          Erholsamer Schlaf = Tief- plus REM-Anteil (Zielbereich etwa 40–50 %).
        </p>
      </>
    ),
  },
  {
    key: 'stress',
    title: 'Stress (0–3)',
    body: (
      <p>
        Der Stress-Score vergleicht deine Herzfrequenz (bzw. Garmins Stresswerte) im Wachzustand mit der 14-Tage-Baseline.
        0 ist sehr niedrig, 3 entspricht deinem persönlichen Spitzenstress.
      </p>
    ),
  },
]

export interface ScoringInfoSheetProps {
  open: boolean
  onClose: () => void
  /** Welcher Abschnitt gezeigt wird; 'all' zeigt alle. */
  topic?: ScoringTopic
}

/** Info-Fenster "Wie wird das berechnet?" (Kurzform von docs/SCORING.md). */
export function ScoringInfoSheet({ open, onClose, topic = 'all' }: ScoringInfoSheetProps) {
  const sections = topic === 'all' ? SECTIONS : SECTIONS.filter((s) => s.key === topic)
  return (
    <InfoSheet open={open} onClose={onClose} title="Wie wird das berechnet?">
      <div className="prose">
        <p className="prose__lead">
          Alle Werte sind <strong>eigene Näherungen</strong> aus Garmin-Rohdaten – nicht identisch mit WHOOP und keine
          medizinischen Werte. Die Formeln sind Annahmen und liegen zentral in der Sync-Konfiguration.
        </p>
        {sections.map((s) => (
          <section key={s.key}>
            <h3>{s.title}</h3>
            {s.body}
          </section>
        ))}
        <p className="xs">Ausführlich: docs/SCORING.md im Projekt.</p>
      </div>
    </InfoSheet>
  )
}

/**
 * Pflicht-Fußzeile auf Home, Recovery-, Strain-, Schlaf-Detail und Berichten (SPEC 6.5):
 * "Eigene Näherung – nicht identisch mit WHOOP, keine medizinischen Werte." plus Info-Sheet.
 */
export function ApproxNote({ topic = 'all' }: { topic?: ScoringTopic }) {
  const [open, setOpen] = useState(false)
  return (
    <footer className="approx">
      <p>Eigene Näherung – nicht identisch mit WHOOP, keine medizinischen Werte.</p>
      <button type="button" className="btn btn--link" onClick={() => setOpen(true)}>Wie wird das berechnet?</button>
      <ScoringInfoSheet open={open} onClose={() => setOpen(false)} topic={topic} />
    </footer>
  )
}
