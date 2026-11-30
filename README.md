# Puls

**Puls** ist eine private, installierbare Web-App für genau eine Person. Sie holt mehrmals am Tag die Daten einer **Garmin Fenix 8** ab, berechnet daraus **Recovery, Strain und Schlafleistung** nach dem Vorbild von WHOOP (als eigene Näherung) und zeigt alles im dunklen Design auf Deutsch an, zuerst für das Handy.

> **Nicht von WHOOP, nicht affiliiert.** Puls hat mit WHOOP nichts zu tun und nutzt keine WHOOP-Marken. Alle Scores sind **eigene Näherungen** und keine medizinischen Werte. Siehe [docs/SCORING.md](docs/SCORING.md).

> **Wichtig vorab: Noch nie live getestet.** Puls wurde gebaut, ohne dass Zugriff auf Garmin, Supabase oder GitHub bestand. Geprüft sind der Python-Teil (mit nachgebauten Garmin-Antworten), die Web-App im Demo-Modus und die SQL-Datei (nur auf Syntax). **Nicht getestet** sind der echte Abruf bei Garmin, die echten Feldnamen in Garmins Antworten (Puls probiert mehrere mögliche Namen), die Anmeldung gegen ein echtes Supabase-Projekt und die Menünamen bei GitHub und Supabase. Rechne damit, dass beim ersten Mal ein oder zwei Werte fehlen oder eine kleine Anpassung brauchen. Starte deshalb nach dem ersten erfolgreichen Sync einmal den Modus **`probe`** (siehe [Fehlersuche](docs/TROUBLESHOOTING.md#so-machst-du-einen-probe-lauf)) und lass die Datei prüfen. Die Scores sind eigene Näherungen, keine WHOOP-Formeln und keine medizinischen Werte.

**Zum Einrichten:** [docs/SETUP.md](docs/SETUP.md) (Schritt für Schritt, etwa 45 Minuten, kostenlos).

## Was Puls kann

- **Heute:** drei Ringe für Schlaf, Recovery und Strain, mit jeweils einer Detailseite. Garmins eigene Werte (Body Battery, Garmin-Schlafscore) stehen klein daneben als Gegencheck.
- **Recovery** (1 bis 99 %) aus HRV, Ruhepuls, Atemfrequenz und Schlaf gegen deine 14-Tage-Baseline.
- **Strain** (0 bis 21) aus dem Herzfrequenz-Verlauf des Tages, mit Zeit in den Herzfrequenzzonen.
- **Schlaf:** Schlafleistung, Schlafbedarf, Schlafschuld, Effizienz, Konsistenz und Schlafphasen.
- **Trends** für 7, 30 und 90 Tage, mit **Ereignis-Markern** (Klausur, Wettkampf, Reise, Krankheit) in jedem Diagramm.
- **Aktivitäten** mit Strain-Anteil und Zonenverteilung.
- **Coaching:** Strain-Ziel für heute passend zur Recovery und ein Schlafplaner mit Bettzeit-Empfehlung.
- **Journal** mit täglichen Ja/Nein-Fragen und **Impacts** (wie wirken sich Gewohnheiten auf die Recovery aus).
- **Stress-Monitor** (Skala 0 bis 3) und **Health-Monitor** (HRV, Ruhepuls, Atemfrequenz, SpO2: unauffällig oder auffällig gegenüber deinem 30-Tage-Normalbereich).
- **Wochen- und Monatsberichte** mit Heatmaps und **Healthspan-Light** (eine Spielerei ohne medizinische Aussage).
- **Demo-Modus** mit Beispieldaten (ohne Konto und ohne Netzwerk) und **PWA** (auf dem Handy installierbar).

Bewusst nicht enthalten: EKG, Blutdruck, Bluttests, soziale Funktionen, Zyklus-Funktionen, Kraft-Logbuch, CSV-Export, mehrere Nutzer.

## Architektur in 6 Zeilen

1. Die Fenix 8 synchronisiert sich wie gewohnt mit **Garmin Connect**.
2. **GitHub Actions** (Workflow "Sync", 6-mal am Tag) ruft die offizielle **Garmin Personal API** ab (nur lesend, mit deinem eigenen Schlüssel).
3. Ein **Python-Programm** (`sync/`) liest die Antworten defensiv ein und berechnet Recovery, Strain, Schlaf und die übrigen Kennzahlen.
4. **Supabase** (Postgres-Datenbank mit Login und Zugriffsregeln pro Zeile) speichert die Ergebnisse.
5. **GitHub Pages** liefert die statische Web-App (`web/`, Vite, React, TypeScript, PWA) aus. Der Workflow "Deploy" baut sie.
6. Genau **zwei Konten** (GitHub und Supabase), keine Kosten, kein eigener Server. Die App liest nach dem Login direkt aus Supabase.

## Ordnerübersicht

```
.
├─ web/                  Frontend: die Web-App (Vite, React, TypeScript, PWA)
├─ sync/                 Python-Sync: Garmin-Abruf, Parser, Scoring, Schreiben nach Supabase, Tests
├─ supabase/
│  └─ schema.sql         Datenbank: Tabellen und Zugriffsregeln (einmal im SQL Editor ausführen)
├─ .github/workflows/
│  ├─ sync.yml           Workflow "Sync" (Zeitplan 6-mal am Tag, auch von Hand startbar)
│  └─ deploy.yml         Workflow "Deploy" (baut die Seite und veröffentlicht sie auf GitHub Pages)
└─ docs/
   ├─ SETUP.md           Schritt-für-Schritt-Anleitung zum Einrichten (Deutsch)
   ├─ SCORING.md         Erklärung aller Kennzahlen und Formeln
   └─ TROUBLESHOOTING.md Fehlersuche: Symptom, Ursache, Lösung
```

Dazu: [docs/SPEC.md](docs/SPEC.md) (die technische Spezifikation).

## Bekannte Grenzen

- **Zeitumstellung:** Die Tagesverläufe haben ein festes Raster von 24 Stunden. An dem einen Tag im Herbst mit 25 Stunden fehlt im Verlauf die letzte Stunde (Strain und Schlaf bleiben davon weitgehend unberührt). Im Frühjahr bleibt die letzte Stunde leer.
- **Scores:** Eigene Näherungen mit festen Annahmen (siehe [docs/SCORING.md](docs/SCORING.md)), nicht mit WHOOP oder Garmin vergleichbar.
- **Garmin-Schlüssel:** Der Garmin-Schlüssel läuft nach der gewählten Dauer ab (30 bis 365 Tage) und muss dann erneuert werden. Die App erinnert daran.

## Datenschutz in Kürze

- **Der Code ist öffentlich** (das Repository muss für kostenloses GitHub Pages öffentlich sein). Öffentlich sind auch die Supabase-Adresse, der öffentliche Anon-/Publishable-Schlüssel und die Protokolle der GitHub Actions.
- **Deine Daten sind privat.** Sie liegen in deiner Supabase-Datenbank. Zugriffsregeln (Row Level Security) erlauben nur dem angemeldeten Besitzer, sie zu lesen. Die Registrierung ist gesperrt.
- **Schlüssel gehören nicht in den Code.** Der Garmin-Schlüssel und der geheime Supabase-Schlüssel liegen ausschließlich als **GitHub-Secrets** im Repo. Die Protokolle enthalten weder Schlüssel noch Gesundheitswerte.
- Der Garmin-Zugang ist ein persönlicher, nur lesender Schlüssel für die eigenen Daten, nicht für Apps mit mehreren Nutzern.

## Für Entwickler (optional)

Zum Ausprobieren ohne Garmin und ohne Supabase:

```
cd web
npm ci
npm run dev
```

Öffne dann die angezeigte Adresse mit `?demo` am Ende, um die App mit Beispieldaten zu sehen. Die Tests des Python-Teils laufen mit `pip install -r sync/requirements.txt` und anschließend `python -m pytest sync/tests`, ohne Netzwerk.

## Lizenz-Hinweis

Der Abruf bei Garmin nutzt den offiziellen Python-Client **`garmin-connect-personal-api-python`**, der unter der **Apache License 2.0** steht. Er wird als Abhängigkeit installiert (`sync/requirements.txt`) und ist nicht in dieses Repository hineinkopiert. Für den Puls-Code selbst legt dieses Repository keine eigene Lizenz fest, solange keine `LICENSE`-Datei im Wurzelordner liegt. Wenn du den Code weitergeben möchtest, ergänze eine passende Lizenz.

*Garmin und WHOOP sind Marken ihrer jeweiligen Inhaber. Puls steht mit keinem von beiden in Verbindung.*
