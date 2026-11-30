# Wie rechnet Puls? Recovery, Strain, Schlaf und Co.

Diese Datei erklärt, wie Puls aus den Rohdaten deiner Garmin Fenix 8 seine Kennzahlen berechnet. Sie beginnt mit einer **Kurzfassung** (sie wird in der App im Info-Fenster "Wie wird gerechnet?" angezeigt). Danach folgt die **Langfassung** mit allen Formeln und Zahlen.

---

## Kurzfassung (für das Info-Fenster in der App)

- Alle Werte sind eigene Näherungen, nicht identisch mit WHOOP und keine medizinischen Werte.
- Recovery (1–99 %): HRV, Ruhepuls, Atemfrequenz und Schlaf gegen deine letzten 14 Tage. Rot 1–33, Gelb 34–66, Grün 67–99.
- Strain (0–21): Belastung aus dem Herzfrequenz-Verlauf des Tages. Leicht 0–9, Moderat 10–13, Hoch 14–17, All Out 18–21.
- Schlafleistung: geschlafene Zeit geteilt durch deinen Schlafbedarf (höchstens 100 %).
- Schlafbedarf: Grundbedarf, plus Zuschlag nach harten Tagen, plus Teil der Schlafschuld, minus Nickerchen.
- Effizienz: Schlafzeit im Verhältnis zur Zeit im Bett. Konsistenz: wie ähnlich deine Schlafzeiten über 4 Tage sind.
- Stress (0–3): dein Puls bzw. Garmin-Stress gegen deine 14-Tage-Baseline. 1 ist typisch, 3 ist dein Spitzenstress.
- Health-Monitor: Liegen HRV, Ruhepuls, Atemfrequenz und SpO2 in deinem Normalbereich der letzten 30 Tage?
- Coaching-Ziel: Je besser die Recovery am Morgen, desto höher der empfohlene Strain für heute.
- Journal-Impacts: Vergleich deiner Recovery nach Ja- und Nein-Tagen. Ein Zusammenhang, kein Beweis.
- Healthspan-Light: Spielerei ohne medizinische Aussage, die deine Gewohnheiten mit öffentlichen Empfehlungen vergleicht.
- Baseline = dein eigener Durchschnitt der letzten Tage. In den ersten Tagen sind Werte "vorläufig".

---

## Langfassung

### 0. Ehrlich vorab: Was ist hier "echt" und was selbst ausgedacht?

WHOOP veröffentlicht seine Formeln nicht. Alle Gleichungen und Zahlen in diesem Dokument sind **eigene Annahmen** von Puls. Sie sind so gewählt, dass sie sich vernünftig verhalten (zum Beispiel: durchschnittliche Werte ergeben eine mittlere Recovery), aber niemand hat sie gegen WHOOP-Messungen geprüft. Rechne damit, dass Puls und WHOOP bei denselben Daten unterschiedliche Zahlen zeigen würden.

Woran sich Puls an **öffentlichen Angaben von WHOOP** orientiert:

| Was | Angelehnt an WHOOP |
|---|---|
| Skalen und Farbgrenzen | Recovery 0–100 % mit Rot 1–33, Gelb 34–66, Grün 67–99 |
| Strain-Skala und Zonen | 0–21, logarithmisch; Leicht 0–9, Moderat 10–13, Hoch 14–17, All Out 18–21 |
| Stress-Skala | 0 bis 3 |
| Eingangsgrößen der Recovery | HRV, Ruhepuls, Schlafleistung, Atemfrequenz (mit geringem Gewicht) |
| Herzfrequenzzonen | Methode "Herzfrequenzreserve" mit dem Ruhepuls als 14-Tage-Mittel (die Prozentgrenzen der Zonen sind **nicht** von WHOOP) |
| Baseline | 14 Tage |
| Schlafbedarf | besteht aus Grundbedarf, Belastung, Schlafschuld und Nickerchen |
| Schlaf-Kennzahlen | Effizienz als Schlafzeit durch Zeit im Bett, Konsistenz über 4 Tage, Schlafziele 100 / 85 / 70 % |
| Healthspan-Idee | Vergleich mit öffentlichen Gesundheitsempfehlungen |

Alles andere ist **eigene Näherung**: die konkreten Gewichte, die Rechenformeln, die Konstanten und die Zahlen dahinter. Die Strain-Berechnung nutzt außerdem die **Banister-TRIMP-Formel**. Das ist eine bekannte Formel aus der Sportwissenschaft und nicht von WHOOP.

Wichtig:

- Puls ist **nicht von WHOOP** und nicht mit WHOOP verbunden.
- Keine der Zahlen ist ein medizinischer Wert. Puls stellt keine Diagnosen. Bei anhaltenden Auffälligkeiten oder wenn du dich krank fühlst: ärztlich abklären lassen.
- Garmins eigene Werte (Body Battery, Garmin-Schlafscore) fließen **nicht** in die Berechnung ein. Sie stehen nur klein daneben, damit du vergleichen kannst.

Die aktuelle Version der Berechnung heißt `1.0.0`. Sie wird bei jedem berechneten Tag mitgespeichert.

### 1. Gemeinsame Bausteine

**Wo wird gerechnet?** Nicht in der App. Der Sync-Lauf in GitHub Actions holt die Rohdaten von Garmin, rechnet alles aus und speichert die Ergebnisse in Supabase. Die App zeigt nur an, was dort steht. (Der Schlafplaner in der App rechnet die Bettzeit für andere Ziele lokal mit derselben Formel nach.)

**Welcher Tag gehört wohin?** Schlaf zählt zum Tag, an dem du **aufwachst**. Die Zeile für den 24.11. enthält also die Nacht, die am Morgen des 24.11. endete, die Recovery vom 24.11., den Strain des Tages 24.11. und den Schlafbedarf für die kommende Nacht.

**Baseline** heißt: dein eigener Durchschnitt. Für einen Tag D schaut Puls auf die Tage D−14 bis D−1 (oder D−30 bis D−1, wenn du in den Einstellungen 30 Tage gewählt hast) und nimmt nur die Tage, an denen es einen Wert gibt.

**Standardabweichung** (kurz SD) ist ein Maß dafür, wie stark dein Wert normalerweise schwankt. Puls nimmt dafür die Stichproben-SD (Teilung durch n−1). Damit winzige Schwankungen nicht zu riesigen Ausschlägen führen, gibt es eine Untergrenze ("Floor"):

| Größe | Untergrenze der SD |
|---|---|
| HRV (logarithmiert) | 0,05 |
| Ruhepuls | 1,5 Schläge pro Minute |
| Atemfrequenz | 0,3 Atemzüge pro Minute |

**z-Wert** heißt: Wie viele "typische Schwankungen" liegt dein heutiger Wert über oder unter deinem Durchschnitt? Also `z = (heute − Durchschnitt) / SD`. Ein z von 0 bedeutet "genau wie sonst", +1 bedeutet "deutlich besser als sonst" (so etwas kommt grob nur an jedem sechsten Tag vor), −2 bedeutet "klar schlechter als sonst". Puls begrenzt z auf −3 bis +3, damit ein einzelner Ausreißer nicht alles bestimmt.

**Wie viele Tage braucht Puls?**

| Anzahl Tage mit Wert in der Baseline | Folge |
|---|---|
| weniger als 4 | kein Score, Hinweis "Baseline wird aufgebaut (x/4 Tage)" |
| 4 bis 6 | Score wird berechnet, aber mit dem Chip "vorläufig" |
| 7 oder mehr | normaler Score |

Deshalb erscheint bei einer ganz neuen Uhr erst nach ein paar Tagen eine Recovery. Der erste Sync lädt die Garmin-Historie rückwärts nach (siehe SETUP.md). Sind dort schon genug Tage vorhanden, ist die Baseline sofort da.

### 2. Recovery (1 bis 99 %)

**Frage, die sie beantwortet:** Wie gut hat sich dein Körper über Nacht im Vergleich zu deinem Normalzustand erholt?

**Eingänge und Gewichte:**

| Eingang | Besser, wenn ... | Gewicht | Vergleichswert |
|---|---|---|---|
| HRV (nächtlicher Mittelwert, als Logarithmus) | höher | 0,55 | deine Baseline |
| Ruhepuls | niedriger | 0,25 | deine Baseline |
| Atemfrequenz | niedriger | 0,05 | deine Baseline |
| Schlafleistung | höher | 0,15 | feste Skala: 85 % ist neutral |

Der Logarithmus bei der HRV sorgt dafür, dass prozentuale Veränderungen zählen und nicht absolute Millisekunden. Ruhepuls und Atemfrequenz werden "umgedreht": Ein niedrigerer Wert als sonst ergibt ein positives z.

**Rechenweg:**

```
z_hrv   = z-Wert von ln(HRV)
z_rhr   = - z-Wert des Ruhepulses            (niedriger ist besser)
z_resp  = - z-Wert der Atemfrequenz          (niedriger ist besser)
s_sleep = (Schlafleistung - 85) / 15         (jeweils auf -3 .. +3 begrenzt)

C = gewichteter Mittelwert (0,55 / 0,25 / 0,05 / 0,15), nur über die vorhandenen Eingänge

Recovery = 1 + 98 / (1 + e^( -1,2 * (C + 0,2) ))      gerundet, begrenzt auf 1 .. 99
```

Die Formel mit `e^` ist eine S-Kurve: Sie macht aus dem Mischwert C (der grob zwischen −3 und +3 liegt) eine Zahl zwischen 1 und 99. In der Mitte ist sie steil, an den Enden flach. Der Zusatz `+ 0,2` und die Steilheit `1,2` sind eigene Festlegungen, damit ein ganz durchschnittlicher Tag knapp über der Mitte landet.

**Beispiele (aus den eingebauten Plausibilitätstests):**

| Situation | C | Recovery | Farbe |
|---|---|---|---|
| Alles genau durchschnittlich, Schlafleistung 85 % | 0 | 56 | gelb |
| HRV +1 SD, Ruhepuls 1 SD niedriger, Schlaf 100 % | 0,95 | 79 | grün |
| HRV −2 SD, Ruhepuls +1,5 SD, Atemfrequenz +2 SD, Schlaf 60 % | −1,83 | 13 | rot |

Zum Gefühl für die Kurve (gerundet): C = −1 ergibt etwa 28, C = −0,5 etwa 41, C = 0,5 etwa 69, C = 1,5 etwa 88.

**Wenn Eingänge fehlen:**

- Es zählen nur die vorhandenen Eingänge, die Gewichte werden entsprechend angepasst. Fehlt die HRV, wird das als `no_hrv` vermerkt.
- Mindestens nötig: HRV **oder** Ruhepuls von heute, und dafür eine Baseline mit mindestens 4 Werten. Sonst gibt es keine Recovery.
- Sind die Schlafdaten von heute noch nicht von Garmin eingetroffen, zeigt die App "Wartet auf Schlafdaten". Beim nächsten Sync wird die Recovery automatisch nachberechnet.
- Der Ruhepuls kommt bevorzugt aus dem Tages-Herzfrequenz-Datensatz von Garmin; fehlt der, aus der Tageszusammenfassung, zuletzt aus den Schlafdaten.

### 3. Strain (0 bis 21)

**Frage, die er beantwortet:** Wie stark hat dein Herz-Kreislauf-System heute gearbeitet, den ganzen Tag über, nicht nur beim Training?

**Schritt 1: Wie hoch ist dein Puls im Verhältnis zu deinem Spielraum?** Puls nutzt die **Herzfrequenzreserve** (HRR). Das ist der Abstand zwischen Ruhepuls und maximalem Puls:

```
HRr = (Puls - Ruhepuls) / (Maximalpuls - Ruhepuls),  begrenzt auf 0 .. 1
```

0 bedeutet Ruhe, 1 bedeutet Maximum. Beispiel: Ruhepuls 50, Maximalpuls 200, aktueller Puls 125 ergibt (125 − 50) / 150 = 0,5.

Woher kommen die beiden Werte?

- **Ruhepuls:** Mittel deiner Ruhepulse der letzten 14 Tage (heute eingeschlossen). Fehlt das, der Ruhepuls von heute, sonst 60.
- **Maximalpuls**, in dieser Reihenfolge: dein Wert aus den Einstellungen, dann der Wert aus Garmins Herzfrequenzzonen, dann die Schätzung `208 − 0,7 × Alter` (Tanaka-Formel), zuletzt 190. Bei einer Schätzung steht der Hinweis `max_hr_estimated` dabei.

**Schritt 2: Belastung aufsummieren (TRIMP).** Für jeden 2-Minuten-Abschnitt des Tages, in dem du mindestens 25 % deiner Herzfrequenzreserve erreichst, zählt:

```
Beitrag = Minuten * HRr * 0,64 * e^( y * HRr )        y = 1,92 (männlich) oder 1,67 (weiblich)
TRIMP   = Summe aller Beiträge des Tages
```

Das ist die Formel von Banister (Sportwissenschaft). Der e-Term sorgt dafür, dass hohe Pulswerte überproportional zählen. Abschnitte unter 25 % HRR zählen nicht. Abschnitte ohne Messwert (Lücken in den Daten) zählen ebenfalls nicht.

Zum Gefühl: Eine Minute bei 30 % HRR ergibt etwa 0,34, bei 50 % etwa 0,84, bei 75 % etwa 2,03, bei 90 % etwa 3,24 (männlich).

**Schritt 3: Auf die Skala 0 bis 21 bringen** (logarithmisch, begrenzt auf 21):

```
Strain = 5,2 * ln( 1 + TRIMP / 10 )         auf eine Nachkommastelle gerundet
```

Weil der Logarithmus anfangs steil und später flach ist, sind die ersten Strain-Punkte schnell erreicht, die letzten brauchen sehr viel mehr Belastung.

| TRIMP | Strain | Bedeutung |
|---|---|---|
| 10 | 3,6 | Leicht |
| 30 | 7,2 | Leicht |
| 60 | 10,1 | Moderat |
| 100 | 12,5 | Moderat |
| 152 | 14,5 | Hoch |
| 250 | 16,9 | Hoch |
| 387 | 19,1 | All Out |
| ab ca. 560 | 21 | Obergrenze |

**Strain-Zonen:** Leicht 0–9, Moderat 10–13, Hoch 14–17, All Out 18–21 (so nennt es auch WHOOP).

**Beispiele (aus den Plausibilitätstests, Ruhepuls 50, Maximalpuls 200, männlich):**

- Tag ohne Sport, 60 bis 120 Minuten Gehen bei etwa 30 % HRR: TRIMP etwa 20 bis 41, also Strain etwa 5,8 bis 8,5.
- Harte 60-Minuten-Einheit bei 75 bis 85 % HRR plus Alltag: TRIMP etwa 152 bis 197, also Strain etwa 14,5 bis 15,8.
- 150 Minuten bei 80 % HRR plus Alltag: TRIMP etwa 387, also Strain etwa 19,1.
- Dieselbe harte Einheit als weibliche Person: etwas niedriger (etwa 14,3), weil die Konstante y kleiner ist.

**Herzfrequenzzonen** (eigene Prozentgrenzen, bezogen auf die HRR): Zone 0 unter 50 %, Zone 1 50–60 %, Zone 2 60–70 %, Zone 3 70–80 %, Zone 4 80–90 %, Zone 5 ab 90 %. Die Zeit in den Zonen wird in 2-Minuten-Abschnitten gezählt. Zone 0 zählt nur tagsüber (nicht während des Schlafs), die Zonen 1 bis 5 ganztägig.

**Wenn Daten fehlen:**

- Weniger als 8 Stunden gültige Herzfrequenz am Tag: Der Strain wird trotzdem berechnet, bekommt aber den Hinweis `hr_series_sparse` (kann zu niedrig sein, zum Beispiel wenn du die Uhr zeitweise nicht getragen hast).
- Gar kein Tagesverlauf der Herzfrequenz: Puls schätzt den Strain aus deinen Aktivitäten (Grundlast 15 plus Zeit in Garmins Pulszonen). Die App schreibt dann "Ohne HF-Tagesverlauf aus Aktivitäten geschätzt". Das ist gröber.
- Weder Verlauf noch Aktivitäten: kein Strain ("–").

**Strain einer einzelnen Aktivität:** Gleiche Rechnung, aber nur für das Zeitfenster der Aktivität. Dazu gehört der **Anteil am Tages-TRIMP** in Prozent (nie mehr als 100).

### 4. Schlaf

Gerechnet wird mit der **Schlafzeit** (leicht + tief + REM, ohne Wachphasen). Fehlen die Phasen, nimmt Puls die Gesamtschlafdauer und vermerkt `sleep_stages_missing`.

#### 4.1 Schlafbedarf

```
Belastungszuschlag = min( 45 , max( 0 , Strain des Vortags - 10 ) * 4 )      in Minuten
```

Heißt: Alles über Strain 10 erhöht deinen Bedarf um 4 Minuten pro Strain-Punkt, höchstens um 45 Minuten.

```
Defizit einer Nacht = max( 0 , Grundbedarf + Belastungszuschlag dieser Nacht - tatsächliche Schlafzeit )

Schlafschuld = min( 90 , 0,5 * Defizit(gestern) + 0,3 * Defizit(vorgestern) + 0,2 * Defizit(vor 3 Tagen) )
               (fehlende Nächte zählen als 0)

Nickerchen-Gutschrift = min( 60 , Nickerchen des Vortags in Minuten )

Schlafbedarf = Grundbedarf + Belastungszuschlag + Schlafschuld - Nickerchen-Gutschrift
```

Der **Grundbedarf** ist deine Einstellung (Standard 8:00 Stunden). Die Schlafschuld ist gedeckelt (90 Minuten) und die jüngsten Nächte zählen stärker als ältere. Du musst also nicht ewig "nachschlafen".

**Beispiel:** Grundbedarf 480 Minuten, gestern Strain 16, Defizite von 60 / 0 / 30 Minuten, Nickerchen 20 Minuten: Zuschlag = (16 − 10) × 4 = 24; Schuld = 0,5·60 + 0,3·0 + 0,2·30 = 36; Bedarf = 480 + 24 + 36 − 20 = **520 Minuten** (8:40 Stunden). Hast du 442 Minuten geschlafen, ergibt das eine Schlafleistung von 85 %.

Der **Schlafbedarf für die kommende Nacht** (steht auf der Coaching-Seite) wird genauso gerechnet, nur mit dem heutigen Strain (Stand des letzten Syncs), dem Nickerchen von heute und den Defiziten der letzten drei Nächte (inklusive der Nacht, die heute Morgen endete).

#### 4.2 Schlafleistung

```
Schlafleistung = min( 100 , Schlafzeit / Schlafbedarf * 100 )      gerundet
```

100 % heißt: Du hast so viel geschlafen, wie du laut Berechnung heute gebraucht hättest. Mehr als 100 % gibt es nicht.

#### 4.3 Schlafeffizienz

```
Effizienz = Schlafzeit / Zeit im Bett * 100
```

Zeit im Bett ist die Zeit zwischen Einschlafen/Bettzeit und Aufwachen laut Garmin. Fehlt sie, nimmt Puls Schlafzeit plus Wachzeit.

#### 4.4 Erholsamer Schlaf

```
Erholsamer Schlaf = (Tiefschlaf + REM) / Schlafzeit * 100
```

Als Zielbereich zeigt die App 40 bis 50 % (so nennt es WHOOP).

#### 4.5 Schlafkonsistenz

Die Konsistenz sagt, wie ähnlich deine Bett- und Aufwachzeiten über die letzten 4 Nächte sind. Gerechnet wird mit den Nächten D−3 bis D (mindestens 3 Nächte mit Zeiten sind nötig).

- Bett- und Aufwachzeit werden als Minuten ab 12:00 Uhr am Vortag gemessen. So gibt es keinen Sprung um Mitternacht.
- Daraus wird je die Standardabweichung (Populations-SD) berechnet: `sd_bett` und `sd_wach`.

```
Konsistenz = 100 - ( (sd_bett + sd_wach) / 2 ) * 100 / 90         auf 0 .. 100 begrenzt, gerundet
```

Schwanken Bett- und Aufwachzeit im Schnitt um 90 Minuten, ist die Konsistenz 0. **Beispiel:** Bettzeiten 23:00 / 23:10 / 22:50 / 23:00 und immer 06:30 aufwachen ergibt etwa 96.

#### 4.6 Bettzeit-Empfehlung (Schlafplaner)

```
Effizienz-Annahme = Mittel deiner Effizienz der letzten 14 Nächte (zwischen 80 und 98 % begrenzt, ohne Daten 90 %)
Zeit im Bett      = Schlafbedarf * Ziel(%) / Effizienz-Annahme
Bettzeit          = Weckzeit - Zeit im Bett, auf 5 Minuten abgerundet (also lieber früher)
```

Das **Ziel** sind die Schlafziele 100 % (Höchstleistung), 85 % (Leistung) und 70 % (Erholt genug). Die **Weckzeit** ist die Werktags-Weckzeit für Nächte vor Montag bis Freitag, sonst die Wochenend-Weckzeit (beide in den Einstellungen).

**Beispiel:** Weckzeit 06:30, Bedarf 480 Minuten, Ziel 100 %, Effizienz 0,92: Zeit im Bett = 480 / 0,92 ≈ 522 Minuten (8:42 Stunden); Bettzeit = 06:30 − 8:42 = 21:48, abgerundet auf **21:45**.

### 5. Stress-Monitor (0 bis 3)

**Frage, die er beantwortet:** Wie angespannt warst du tagsüber im Vergleich zu deinem eigenen Normalzustand?

Puls vergleicht jeden Messabschnitt des Wachzustands mit deiner **14-Tage-Baseline** (Mittel μ und SD σ der Wachabschnitte der letzten 14 Tage; σ mindestens 3):

```
s = 1 + (Wert - μ) / σ         auf 0 .. 3 begrenzt
```

- **Quelle A (bevorzugt):** Garmins Stresswerte (0 bis 100, negative Werte bedeuten "nicht messbar" und werden ignoriert).
- **Quelle B (Ersatz, wenn Garmin keine Stressreihe liefert):** dein Puls über dem Ruhepuls (Puls minus Ruhepuls), nur in Abschnitten ohne Aktivität, mit derselben Umrechnung. Geht auch das nicht, gibt es keinen Stress-Verlauf (Markierung `no_stress_series`).
- Ohne Verlauf, aber mit Garmins Tagesdurchschnitt: Der Tagesschnitt wird gegen die 14-Tage-Tagesmittel eingeordnet.

**Tageswert:** Mittel der Wach-Abschnitte (eine Nachkommastelle). Dazu zählt Puls die Minuten mit Stress ab 2 als "hoch".

**Bedeutung der Skala:** Genau dein Durchschnitt ergibt **1**. Die App ordnet ein: 0 bis 1 Niedrig, 1 bis 2 Mittel, 2 bis 3 Hoch. 3 heißt: deutlich über deinem üblichen Niveau, also dein persönlicher Spitzenstress.

**Beispiel:** μ = 30, σ = 8. Ein Wert von 46 ergibt 3,0; ein Wert von 30 ergibt 1,0; ein Wert von 10 ergibt 0,0.

Mindestens 4 Tage Baseline sind nötig.

### 6. Health-Monitor

**Frage, die er beantwortet:** Liegen deine wichtigsten Körperwerte heute im Rahmen deines Normalen?

Geprüft werden **HRV, Ruhepuls, Atemfrequenz und SpO2** (Sauerstoffsättigung). Als Vergleich dient deine Baseline der **letzten 30 Tage** mit mindestens 7 Werten, sonst steht dort "Zu wenig Daten".

- **Normalbereich:** Mittel ± 2 SD. (Untergrenzen der SD: HRV logarithmiert 0,08; Ruhepuls 2; Atemfrequenz 0,5; SpO2 1. Die HRV-Grenzen werden in Millisekunden zurückgerechnet.)
- **Auffällig ist nur die "schlechte" Richtung:** bei der HRV nach unten, bei Ruhepuls und Atemfrequenz nach oben, bei SpO2 nach unten. In die gute Richtung ist immer alles in Ordnung.

| Status je Kennzahl | Wann |
|---|---|
| ok (grüner Haken) | im Normalbereich oder in die gute Richtung |
| warn (orangefarbenes Ausrufezeichen) | außerhalb des Normalbereichs |
| alert (rotes Ausrufezeichen) | deutlich außerhalb (mehr als 3 SD) oder SpO2 unter 90 % |
| Zu wenig Daten | weniger als 7 Werte in 30 Tagen |

**Tagesstatus:** `alert`, wenn eine Kennzahl `alert` ist oder mindestens zwei `warn` sind. `warn`, wenn genau eine Kennzahl `warn` ist. `ok`, wenn alle vorhandenen Kennzahlen ok sind. Sonst "zu wenig Daten".

**Beispiel:** Ruhepuls 58 bei Mittel 50 und SD 2 ergibt z = 4, also `alert`. Ruhepuls 47 ist besser als sonst und damit `ok`.

Der Health-Monitor ist **keine medizinische Diagnose**. Mehrere auffällige Werte können auf eine beginnende Erkältung, Stress oder wenig Schlaf hindeuten, müssen es aber nicht.

### 7. Coaching-Ziel (Strain-Korridor)

**Frage, die es beantwortet:** Wie viel Belastung passt heute zu meiner Erholung?

```
Ziel-Mitte = 6 + 0,12 * Recovery
Korridor   = Ziel-Mitte -/+ 1,5            (auf 0 .. 21 begrenzt)
```

| Recovery | Ziel-Mitte | Korridor |
|---|---|---|
| 20 % (rot) | 8,4 | 6,9 bis 9,9 |
| 50 % (gelb) | 12,0 | 10,5 bis 13,5 |
| 80 % (grün) | 15,6 | 14,1 bis 17,1 |

Fehlt die Recovery von heute, nimmt Puls die letzte bekannte aus den letzten 2 Tagen, sonst 50. Die App zeigt, ob dein bisheriger Strain unter, im oder über dem Korridor liegt. Die Empfehlungstexte dazu: Grün "Gute Voraussetzungen für eine harte Einheit", Gelb "Moderat belasten", Rot "Heute Erholung priorisieren".

Die Bettzeit-Empfehlung steht in Abschnitt 4.6.

### 8. Journal-Impacts

**Frage, die sie beantwortet:** Verändern bestimmte Gewohnheiten meine Recovery am nächsten Morgen?

Puls bildet **Paare**: deine Antwort auf einen Tag d (zum Beispiel "Alkohol getrunken? Ja") und die Recovery von Tag d+1. Betrachtet werden die letzten 90 Tage und nur aktive Fragen.

```
Differenz = Durchschnitts-Recovery nach "Ja" - Durchschnitts-Recovery nach "Nein"      (in Prozentpunkten)
```

| Einordnung | Betrag der Differenz |
|---|---|
| Kein klarer Effekt | unter 3 |
| Leicht positiv / leicht negativ | 3 bis unter 8 |
| Deutlich positiv / deutlich negativ | 8 oder mehr |
| Noch zu wenig Daten | weniger als 5 Antworten in der "Ja"- oder der "Nein"-Gruppe |

Die App zeigt zusätzlich, wie viele Tage in jeder Gruppe stecken (n). Wichtig: Das ist **ein Zusammenhang, kein Beweis**. Wenn du zum Beispiel immer nach harten Trainingstagen "Alkohol" ankreuzt, kann die Recovery wegen des Trainings gesunken sein und nicht wegen des Alkohols. Je mehr Tage zusammenkommen, desto aussagekräftiger wird es.

### 9. Healthspan-Light (Spielerei)

Healthspan-Light vergleicht deine Gewohnheiten der **letzten 30 Tage** mit öffentlichen Gesundheitsempfehlungen und macht daraus eine Spielerei: ein "Alter", das etwas niedriger oder höher als dein echtes Alter ausfällt. **Ohne medizinische Aussage.** Es gibt Zahlen nur, wenn mindestens 14 Tage Daten da sind und mindestens 3 der folgenden Teilwerte berechenbar sind.

Jeder Teilwert liegt zwischen 0 (schlecht) und 1 (Empfehlung erfüllt):

| Teilwert | Berechnung |
|---|---|
| Schlafdauer | Anteil der Nächte mit 7 bis 9 Stunden Schlaf |
| Schlafkonsistenz | (Ø Konsistenz − 50) / 40, begrenzt auf 0..1 |
| Schritte | (Ø Schritte − 2.000) / 6.000, begrenzt auf 0..1 (8.000 Schritte = 1) |
| Zeit in Zonen 1 bis 3 | Minuten pro Woche / 150, höchstens 1 |
| Zeit in Zonen 4 bis 5 | Minuten pro Woche / 75, höchstens 1 |
| Ruhepuls | (75 − Ø Ruhepuls) / 25, begrenzt auf 0..1 |
| VO2max (falls vorhanden) | männlich (VO2max − 35) / 20, weiblich (VO2max − 30) / 20, begrenzt auf 0..1 |

Fehlende Teilwerte werden weggelassen, die übrigen zählen gleich viel. `S` ist der Mittelwert.

```
Wenn S >= 0,6:   Abweichung = -6 * (S - 0,6) / 0,4        (jünger)
Wenn S <  0,6:   Abweichung = +10 * (0,6 - S) / 0,6       (älter)
Healthspan-Alter = dein Alter + Abweichung                (eine Nachkommastelle)
```

| S | Abweichung vom echten Alter |
|---|---|
| 1,0 | −6,0 Jahre |
| 0,8 | −3,0 Jahre |
| 0,6 | 0 Jahre |
| 0,3 | +5,0 Jahre |
| 0 | +10,0 Jahre |

Ohne Alter in den Einstellungen gibt es nur den Teilwert-Mittelwert `S`. Krafttraining und Magermasse (die WHOOP mitrechnet) fehlen in Puls, weil Garmin dafür nichts liefert. Dieses "Alter" ist ausdrücklich eine Spielerei und **kein** biologisches Alter.

### 10. Hinweise, die du in der App sehen kannst

| Hinweis | Bedeutung |
|---|---|
| Baseline wird aufgebaut (x/4 Tage) | zu wenig Tage für einen Score; er erscheint danach automatisch |
| vorläufig | Baseline hat 4 bis 6 Tage; der Wert kann sich noch deutlich ändern |
| Wartet auf Schlafdaten | Garmin hat die Nacht noch nicht geliefert (Uhr synchronisieren; nächster Sync rechnet nach) |
| Ohne HF-Tagesverlauf aus Aktivitäten geschätzt | Strain ist gröber, weil der Tagesverlauf der Herzfrequenz fehlt |
| Phasen nicht verfügbar | Garmin lieferte keine Schlafphasen; Schlafzeit gesamt wird genutzt |
| Maximalpuls geschätzt | Du hast keinen eigenen Wert eingetragen und Garmin lieferte keinen |

Hinter den Hinweisen stehen technische Markierungen, die Puls je Tag speichert: `baseline_insufficient`, `baseline_provisional`, `no_hrv`, `no_rhr`, `no_sleep`, `awaiting_sleep`, `no_hr_series`, `hr_series_sparse`, `no_stress_series`, `sleep_stages_missing`, `max_hr_estimated`.

### 11. Alle Konstanten auf einen Blick

Alle Zahlen stehen an **einer** Stelle im Code: `ScoringConfig` in `sync/scoring.py`. Wenn du etwas ändern willst (zum Beispiel weil dir die Recovery grundsätzlich zu hoch oder zu niedrig vorkommt), ändere dort den Wert und starte in GitHub Actions den Workflow "Sync" mit dem Modus `rescore`. Dann werden alle Tage neu berechnet, ohne dass Garmin noch einmal gefragt wird. Wenn du dir unsicher bist, bitte Claude, die Änderung für dich zu machen.

| Bereich | Konstante (Standardwert) |
|---|---|
| Baseline | mindestens 4 Tage, "vorläufig" unter 7 Tagen; SD-Untergrenzen HRV (ln) 0,05, Ruhepuls 1,5, Atemfrequenz 0,3; z begrenzt auf ±3 |
| Recovery | Gewichte HRV 0,55, Ruhepuls 0,25, Atemfrequenz 0,05, Schlaf 0,15; Schlaf neutral bei 85 %, Skala 15 Punkte; Steilheit 1,2; Versatz 0,2 |
| Strain | Banister y = 1,92 (m) / 1,67 (w), Faktor 0,64; Mindest-HRR 25 %; Lückengrenze 600 s; Skalierung 5,2 und 10; Grundlast im Ersatzfall 15 |
| Zonen (HRR) | Grenzen 50 / 60 / 70 / 80 / 90 %; Zonenmitten im Ersatzfall 55 / 65 / 75 / 85 / 95 % |
| Standardwerte | Ruhepuls 60, Maximalpuls 190 (nur wenn nichts anderes bekannt ist) |
| Schlafbedarf | Zuschlag ab Strain 10 mit 4 Minuten pro Punkt, höchstens 45; Schuld-Gewichte 0,5 / 0,3 / 0,2, höchstens 90; Nickerchen höchstens 60 |
| Konsistenz | 4 Nächte (mindestens 3), 90 Minuten Streuung ergeben 0 |
| Effizienz | Standard 0,90; Begrenzung 0,80 bis 0,98 |
| Stress | SD-Untergrenze 3; "hoch" ab 2,0 |
| Health-Monitor | Fenster 30 Tage, mindestens 7 Werte, ±2 SD, SpO2-Alarm unter 90 % |
| Coaching | Basis 6, 0,12 pro Recovery-Punkt, halbe Korridorbreite 1,5 |
| Healthspan | Fenster 30 Tage, mindestens 14 Tage, neutral 0,6, bestes −6, schlechtestes +10 Jahre |
| Journal | Fenster 90 Tage, mindestens 5 je Gruppe, leicht ab 3, deutlich ab 8 Punkten |

### 12. Glossar

- **HRV** (Herzratenvariabilität): Wie stark der Abstand zwischen zwei Herzschlägen schwankt. Höher bedeutet meist: besser erholt. Puls nutzt Garmins nächtlichen Durchschnitt.
- **Ruhepuls:** Dein niedrigster entspannter Puls, in Schlägen pro Minute.
- **Atemfrequenz:** Atemzüge pro Minute, im Schlaf gemessen.
- **SpO2:** Sauerstoffsättigung des Bluts in Prozent.
- **Baseline:** Dein eigener Durchschnitt der letzten Tage.
- **Standardabweichung (SD):** Wie stark ein Wert normalerweise schwankt.
- **z-Wert:** Abstand zum Durchschnitt, gemessen in Standardabweichungen.
- **Herzfrequenzreserve (HRR):** Spielraum zwischen Ruhepuls und Maximalpuls.
- **TRIMP:** Belastungswert aus Pulshöhe und Dauer (Banister-Formel).
- **Rescore:** Alle Werte aus den schon gespeicherten Daten neu berechnen (Modus `rescore` im Workflow "Sync").
