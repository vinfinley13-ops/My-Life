# Fehlersuche für Puls

Wenn etwas nicht klappt, suche hier dein **Symptom** (was du siehst), lies die **wahrscheinliche Ursache** und probiere die **Lösung**. Die Einrichtung selbst steht in [SETUP.md](SETUP.md), die Erklärung der Zahlen in [SCORING.md](SCORING.md).

## Zuerst die drei wichtigsten Blicke

1. **In die App:** Gibt es ein Banner (gelb oder rot)? Das nennt meist schon den Grund. Unter **Mehr → Einstellungen → Sync-Status** siehst du, wann der letzte Sync erfolgreich war und wie die letzten Läufe ausgingen.
2. **Nach GitHub:** Repo → Reiter **Actions**. Sind die Läufe von **Sync** grün oder rot? Ein Klick auf einen Lauf, dann auf den Job **sync** und auf den Schritt, dessen Name mit **Sync ausführen** beginnt, zeigt das Protokoll. Die Meldungen sind auf Deutsch. Das Protokoll ist öffentlich lesbar und enthält deshalb keine Schlüssel und keine Gesundheitswerte, nur Zählungen, Endpunktnamen und Statuscodes.
3. **Nach Supabase:** Läuft das Projekt, oder ist es pausiert? (Dashboard öffnen, Projekt `puls` auswählen.)

**Goldene Regel:** Schicke **nie** deinen Garmin-Schlüssel oder den geheimen Supabase-Schlüssel an irgendjemanden, auch nicht an Claude, und poste keine Screenshots, auf denen sie zu sehen sind. Hast du es doch getan: Schlüssel sofort ungültig machen und einen neuen erzeugen (siehe "Schlüssel geleakt" unten).

## Was die Lauf-Status bedeuten

Diese Status siehst du in der App unter **Einstellungen → Sync-Status**:

| Status | Bedeutung | Brauchst du etwas zu tun? |
|---|---|---|
| `running` | Der Lauf ist gerade aktiv | nein |
| `success` | Alles hat geklappt | nein |
| `partial` | Mindestens eine Abfrage ist ausgefallen oder das Limit pro Lauf (600 Abfragen bzw. 20 Minuten) war erreicht | nein, der nächste Lauf macht weiter. Erscheint nur als graue Zeile in den Einstellungen, ohne Banner |
| `rate_limited` | Garmin hat gebremst (HTTP 429). Puls hat bewusst sofort aufgehört, das bisher Geholte gespeichert und **nichts wiederholt**. In GitHub ist der Lauf trotzdem grün | nein, warten. Nicht von Hand erneut starten |
| `auth_error` | Garmin-Schlüssel ungültig oder abgelaufen. Der Lauf endet rot, du bekommst eine GitHub-Mail | ja, neuen Schlüssel erzeugen (siehe unten) |
| `failed` | Unerwarteter Fehler, zum Beispiel bei Supabase. Der Lauf endet rot | Protokoll lesen, Tabelle unten |

---

## A. Anmeldung und Webseite

| Symptom | Wahrscheinliche Ursache | Lösung |
|---|---|---|
| Anmeldung: "E-Mail oder Passwort falsch." | Tippfehler; Benutzer gibt es nicht; Benutzer nicht bestätigt (Haken "Auto Confirm" vergessen) | In Supabase **Authentication → Users**: Gibt es den Benutzer, ist er bestätigt? Passwort neu setzen (je nach Oberfläche am Eintrag des Benutzers). Notfalls Benutzer löschen und neu anlegen, dann neue UID im Secret `OWNER_USER_ID` ersetzen und `sync` starten. **Achtung:** Mit dem Benutzer werden auch Journal-Antworten, Ereignisse und Einstellungen gelöscht, die Garmin-Daten holt ein neuer Sync wieder |
| Anmeldeseite zeigt "Konfiguration fehlt" und nur "Demo ansehen" | Die Variablen `VITE_SUPABASE_URL` und/oder `VITE_SUPABASE_ANON_KEY` fehlen, sind falsch benannt oder wurden erst nach dem letzten Deploy angelegt | **Settings → Secrets and variables → Actions → Variables** prüfen (genau diese zwei Namen). Danach **Actions → Deploy → Run workflow**. Variablen wirken erst beim nächsten Deploy |
| Adresse zeigt 404 oder eine leere weiße Seite | **Pages**-Quelle steht nicht auf **GitHub Actions**; **Deploy** nie erfolgreich gelaufen; falsche Adresse (der Pfad ist der Repo-Name, zum Beispiel `/puls/`); Repo wurde nach dem Deploy umbenannt; Repo heißt `DEIN-NUTZERNAME.github.io` (Sonderfall, nicht vorgesehen) | **Settings → Pages → Source: GitHub Actions**. Dann **Actions → Deploy → Run workflow** und auf grün warten. Adresse prüfen: `https://DEIN-NUTZERNAME.github.io/puls/`. Nach einer Umbenennung neu deployen. Beim Sonderfall das Repo unter einem normalen Namen (zum Beispiel `puls`) neu anlegen |
| Der Lauf **Deploy** ist rot, im Protokoll steht etwas von "Pages" | Pages ist noch nicht aktiviert | **Settings → Pages → Source: GitHub Actions** setzen, Deploy erneut starten |
| Der Lauf **Deploy** ist rot, Fehler bei `npm ci` | `web/package-lock.json` fehlt oder wurde beim Upload ausgelassen | Datei ins Repo hochladen (siehe SETUP.md Abschnitt 2), Deploy erneut starten |
| Der Lauf **Deploy** ist rot, Fehler bei `typecheck` oder `build` | Ein Fehler im Code | Die Fehlerzeilen aus dem Protokoll an Claude schicken (sie enthalten keine Geheimnisse) |
| Der Lauf **Deploy** startet nicht, obwohl du etwas geändert hast | Der Deploy startet nur bei Änderungen im Ordner `web/` (oder an der Deploy-Datei) auf dem Branch `main`. Der Keepalive-Commit löst ihn absichtlich nicht aus | **Actions → Deploy → Run workflow** von Hand starten |
| Anmeldung klappt, aber alles ist leer ("Noch keine Daten") | Der Sync ist noch nie erfolgreich gelaufen; oder `OWNER_USER_ID` gehört zu einem anderen Benutzer als dem, mit dem du dich anmeldest | `check` starten (Prüfung 6). Secret `OWNER_USER_ID` mit der UID aus **Authentication → Users** abgleichen. Danach `sync` starten |
| Karte "Daten konnten nicht geladen werden" mit "Erneut versuchen" | Netzwerkproblem, oder das Supabase-Projekt ist pausiert, oder die SQL-Tabellen fehlen | Erst "Erneut versuchen". Dann Supabase-Dashboard prüfen (siehe Abschnitt C) |
| Handy: Die installierte App fragt erneut nach der Anmeldung | Die installierte App (PWA) hat einen eigenen Speicher, getrennt vom Browser | Einmal in der App anmelden, danach bleibst du angemeldet |
| Handy: Nach einem Update sieht die App noch alt aus | Das Seitengerüst kommt aus dem Zwischenspeicher und aktualisiert sich beim nächsten Start | App ganz schließen und neu öffnen. Gesundheitsdaten werden nie aus dem Zwischenspeicher geladen |
| Handy: "Zum Home-Bildschirm" oder "App installieren" fehlt | iPhone: nicht in Safari. Android: nicht in Chrome oder die Seite ist noch nicht ganz geladen | Adresse in Safari (iPhone) bzw. Chrome (Android) öffnen, kurz warten, Menü erneut öffnen |

## B. Sync und Banner

| Symptom | Wahrscheinliche Ursache | Lösung |
|---|---|---|
| Gelbes Banner "Letzter Sync vor ... Std." (älter als 24 Stunden) | (1) GitHub hat den geplanten Workflow **deaktiviert**, weil 60 Tage lang nichts im Repo passiert ist. (2) Die Läufe sind rot (Garmin-Schlüssel, Supabase). (3) GitHub verspätet sich bei hoher Last (kommt vor, meist nur Minuten) | **Actions → Sync** öffnen. Steht dort ein Hinweis, dass der Workflow deaktiviert ist, klicke auf **Enable workflow**. Danach **Run workflow** mit `sync`. Sind die Läufe rot: Protokoll lesen und die passende Zeile in dieser Tabelle suchen. Der Keepalive-Schritt soll die Deaktivierung eigentlich verhindern (siehe unten) |
| Rotes Banner "Garmin-Key ungültig oder abgelaufen" (Status `auth_error`) | Schlüssel abgelaufen, falsch kopiert (zusätzliches Leerzeichen oder Zeilenumbruch) oder in Garmin Connect ungültig gemacht | Neuen Schlüssel erzeugen (SETUP.md Abschnitt 7), Secret `GARMIN_PERSONAL_API_KEY` ersetzen (Stift-Symbol), Ablaufdatum in der App aktualisieren, `check` starten |
| Gelbes Banner "Garmin-Key läuft in x Tagen ab" | Das eingetragene Ablaufdatum ist weniger als 14 Tage entfernt | Schlüssel jetzt erneuern (SETUP.md Abschnitt 16). Rot heißt: schon abgelaufen |
| In den Einstellungen steht "Ablaufdatum eintragen" | Du hast das Ablaufdatum noch nicht eingetragen, deshalb gibt es keine Vorwarnung | Datum aus Garmin Connect bzw. deinem Notizzettel eintragen |
| Sync rot, Meldung über eine fehlende Einstellung (Abbruch mit Exit 2) | Eines der vier Secrets fehlt oder ist falsch benannt (die Meldung nennt den Namen, nie den Wert) | **Settings → Secrets and variables → Actions → Secrets** prüfen: `GARMIN_PERSONAL_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `OWNER_USER_ID`. Genau so geschrieben, unter "Repository secrets" |
| Sync rot (`failed`), Fehler von Supabase | Falsche URL oder falscher Schlüssel; Tabellen fehlen; Supabase vorübergehend nicht erreichbar; Projekt pausiert. (Puls versucht Supabase-Anfragen bei Netzfehlern vorher zweimal erneut) | `check` starten und sehen, welche Prüfung rot ist (SETUP.md Abschnitt 11). Secrets prüfen, SQL erneut ausführen (ist gefahrlos wiederholbar), Dashboard auf "pausiert" prüfen |
| `check` meldet bei Supabase einen Fehler, obwohl URL und Tabellen stimmen | Du nutzt ein neues Schlüsselpaar (`sb_publishable_` / `sb_secret_`), und das Zusammenspiel klappt bei dir nicht | Das **andere** Paar in Supabase unter **Project Settings → API Keys** (Legacy: `anon` und `service_role`) in die Secrets und Variablen eintragen. Dann `check` und **Deploy** erneut |
| Lauf `rate_limited` | Garmin hat zu viele Abfragen bemerkt (HTTP 429). Garmin nennt keine Grenzen | Nichts tun. Puls wiederholt nicht und macht beim nächsten Lauf weiter. Starte nicht mehrmals hintereinander von Hand |
| Lauf `partial` | Einzelne Abfragen sind fehlgeschlagen (zum Beispiel Garmin-Fehler 500) oder das Limit pro Lauf war erreicht | Meist nichts. Taucht **derselbe** Endpunkt unter "fehlgeschlagene Endpunkte" (Einstellungen → Sync-Status) immer wieder auf, mache einen `probe` (siehe unten) |
| Ein Sync-Lauf zeigt "Queued" bzw. "Waiting" | Es läuft schon ein anderer Sync. Zwei gleichzeitig sind absichtlich nicht erlaubt | Warten. Er startet nach dem laufenden |
| Der Job "keepalive" im Protokoll scheitert (Berechtigung verweigert, 403) | Das Repo erlaubt dem Workflow nicht, zu schreiben | **Settings → Actions → General → Workflow permissions** (so heißt es aktuell, kann leicht abweichen) und **Read and write permissions** auswählen, speichern |
| In der Commit-Liste stehen leere Einträge "chore: keepalive ..." | Das ist Absicht: Sie halten den geplanten Workflow wach (siehe SETUP.md Abschnitt 16). Sie erscheinen frühestens nach 45 Tagen ohne andere Änderung | Nichts tun |
| Du bekommst eine GitHub-Mail "Run failed: Sync" | Ein Lauf ist mit einem Fehler beendet (Garmin-Schlüssel, Supabase, fehlendes Secret) | Lauf in **Actions** öffnen und die Meldung lesen, dann die passende Zeile hier suchen. `rate_limited` endet bewusst grün und löst keine Fehlermail aus |
| Der Lauf ist grün, aber ein Wert fehlt in der App | Der Lauf war erfolgreich, aber ein Garmin-Datenfeld wurde nicht erkannt | Abschnitt D, "Werte fehlen" |

## C. Supabase

| Symptom | Wahrscheinliche Ursache | Lösung |
|---|---|---|
| App: "Daten konnten nicht geladen werden", dazu der Hinweis "Supabase-Projekt evtl. pausiert" | Supabase Free pausiert Projekte nach etwa 7 Tagen ohne Aktivität. Der Sync (6-mal am Tag) hält es normalerweise wach, bei längerem Ausfall nicht | Supabase-Dashboard öffnen, Projekt `puls` auswählen und auf **Restore project** bzw. **Resume project** klicken (so heißt es aktuell, kann leicht abweichen: erkennbar an dem Hinweis, dass das Projekt pausiert ist). Warten, bis es wieder läuft, dann in GitHub `sync` von Hand starten |
| Fehlermeldung, dass eine Tabelle nicht existiert | Das SQL aus `supabase/schema.sql` wurde nicht (vollständig) ausgeführt | SQL Editor: Inhalt der Datei erneut einfügen und **Run**. Es ist gefahrlos wiederholbar. Danach 12 Tabellen im Table Editor |
| Tabellen sind da, aber in der App kommen keine Daten an, obwohl der Sync grün ist | Die Zugriffsregeln (RLS) passen nicht zu deinem Benutzer, meist weil `OWNER_USER_ID` falsch ist | `OWNER_USER_ID` abgleichen, `check` starten (Prüfung 6) |
| Jemand fremdes könnte sich registrieren | Sign-ups sind noch an | **Authentication → Sign In / Providers**, Schalter **Allow new users to sign up** ausschalten, **Save changes**. Provider **Email** selbst eingeschaltet lassen |
| Geheimer Supabase-Schlüssel (secret / service_role) wurde veröffentlicht | Versehentlich in Chat, Screenshot oder Code gelandet | In Supabase unter **Project Settings → API Keys** einen neuen Secret Key erzeugen, den alten löschen bzw. abschalten und das Secret `SUPABASE_SERVICE_ROLE_KEY` in GitHub ersetzen. Dann `check`. Nutzt du noch die alte Variante (`service_role`), sieht das Erneuern anders aus: Frage in dem Fall Claude, bevor du etwas änderst |

## D. Daten und Zahlen

| Symptom | Wahrscheinliche Ursache | Lösung |
|---|---|---|
| Heute: "Wartet auf Schlafdaten" | Garmin hat die letzte Nacht noch nicht geliefert. Das passiert oft morgens, weil Schlaf und HRV verspätet ankommen | Uhr mit der Garmin-Connect-App synchronisieren. Der nächste Sync (spätestens im nächsten Zeitplan-Lauf) rechnet die Recovery von selbst nach. Du kannst auch `sync` von Hand starten |
| "Baseline wird aufgebaut (x/4 Tage). Recovery erscheint danach." | Für Recovery braucht Puls mindestens 4 Tage mit Werten als Vergleich | Warten bzw. den Backfill (Historie) zu Ende laufen lassen. Chip "vorläufig" verschwindet ab 7 Tagen |
| Recovery, Strain oder Schlaf fehlen komplett, Werte "–" | Kein Sync gelaufen, Garmin liefert das Datenfeld nicht oder Puls erkennt den Feldnamen nicht | `sync` starten, Status ansehen. Fehlt es weiter: **`probe`** (siehe unten) |
| Werte fehlen oder sind offensichtlich falsch (zum Beispiel Schlaf immer leer) | Garmin hat die genauen Feldnamen seiner Antworten nie öffentlich dokumentiert. Puls probiert mehrere mögliche Namen. Bei dir passt vielleicht keiner. In den Einstellungen stehen unter "Parser-Warnungen" die fehlenden Felder | **`probe`**-Ablauf (siehe unten): Datei herunterladen, an Claude schicken. Nach der Anpassung `reparse` starten |
| Strain mit Hinweis "Ohne HF-Tagesverlauf aus Aktivitäten geschätzt" | Garmin liefert (für diesen Tag) keinen Tagesverlauf der Herzfrequenz, Puls schätzt aus Aktivitäten | Das ist gewollt, nur gröber. Bei Dauerzustand: `probe`. Ohne HF-Verlauf und ohne Aktivitäten bleibt der Strain leer |
| Strain wirkt zu niedrig | Die Uhr wurde zeitweise nicht getragen (Hinweis `hr_series_sparse`, weniger als 8 Stunden gültige Herzfrequenz) | Uhr länger tragen. Der Wert wird trotzdem angezeigt |
| Stress-Verlauf sieht grob aus | Garmin liefert die Stressreihe nicht (dieser Abruf ist optional). Puls rechnet dann aus Herzfrequenz und Ruhepuls | Normal. Nur wenn auch Herzfrequenz fehlt, gibt es keinen Verlauf |
| "Phasen nicht verfügbar" im Schlaf-Detail | Garmin lieferte nur die Gesamtschlafdauer, keine Phasen | Normal bei fehlenden Daten. Dauerhaft: `probe` |
| Die Historie reicht nur wenige Tage oder Wochen zurück | Backfill läuft noch (er geht pro Lauf nur ein Stück weiter), oder Garmin hat nicht mehr Daten (neue Uhr) | In den Einstellungen den Backfill-Fortschritt ansehen. Läufe weiterlaufen lassen. Garmin begrenzt, wie weit zurück Daten reichen, und Puls geht höchstens 3 Jahre zurück |
| Tage oder Uhrzeiten wirken um einen Tag oder um Stunden verschoben | Zeitzone oder Zuordnung von Garmin-Daten zu Kalendertagen weichen ab | In den Einstellungen die Zeitzone prüfen (Standard `Europe/Berlin`). Bleibt es: `probe` für einen betroffenen Tag und die Datei an Claude schicken |
| Nach Änderung von Alter, Geschlecht, Maximalpuls oder Baseline ändern sich alte Tage nicht | Änderungen wirken zunächst nur für neue Tage | In GitHub **Actions → Sync → Run workflow**, **mode** `rescore` |
| Am Tag der Zeitumstellung (Ende Oktober, 25 Stunden) fehlt im Tagesverlauf die letzte Stunde | Die Tagesverläufe haben ein festes Raster aus 720 Plätzen à 2 Minuten, also genau 24 Stunden | Bekannte Grenze, betrifft einen Tag im Jahr. Nichts zu tun |
| Die Zahlen weichen von WHOOP oder von Garmin ab | Puls rechnet **eigene Näherungen**. Es sind weder WHOOP-Formeln noch Garmin-Werte | Das ist kein Fehler. Siehe [SCORING.md](SCORING.md). Wenn dir etwas systematisch zu hoch oder niedrig vorkommt, bitte Claude, die Konstanten anzupassen, dann `rescore` |
| Recovery wirkt nach einem Ruhetag oder einer Krankheit komisch | Die Baseline besteht aus den letzten 14 Tagen und passt sich an | Normal. Das Ereignis (zum Beispiel "Krankheit") kannst du unter **Mehr → Ereignisse** eintragen, damit du es in den Trend-Diagrammen siehst |
| Journal: "Noch zu wenig Daten (x/5)" | Für eine Aussage braucht jede Gruppe (Ja und Nein) mindestens 5 Tage | Weiter Fragen beantworten. Die Einordnung erscheint von selbst. Sie ist immer nur ein Zusammenhang, kein Beweis |
| Healthspan-Light zeigt nichts | Es braucht mindestens 14 Tage Daten im 30-Tage-Fenster. Für das Healthspan-Alter fehlt außerdem dein Alter | Warten und in den Einstellungen das Alter eintragen |
| "Probe-Datei herunterladen" ist leer oder fehlt | Es wurde noch kein `probe`-Lauf gestartet (oder er war rot) | Siehe Ablauf unten. Es werden nur die fünf neuesten Dateien behalten |

---

## So machst du einen Probe-Lauf

Der Probe-Modus fragt bei Garmin für **einen Tag** alle Datenquellen ab und schreibt die rohen Antworten in eine Datei. Damit kann Claude sehen, wie Garmins Antworten wirklich aussehen, und Puls passend einstellen.

1. **Actions → Sync → Run workflow**.
2. Bei **mode** den Eintrag **`probe`** wählen, bei **probe_date** das Datum eintragen (Format `JJJJ-MM-TT`, zum Beispiel `2026-11-28`), am besten ein Tag, an dem du die Uhr getragen hast und an dem Daten fehlen oder komisch sind.
3. **Run workflow**. Warten, bis der Lauf grün ist. Die Datei landet in der Datenbank, **nicht** im öffentlichen Protokoll.
4. In der App: **Mehr → Einstellungen → Probe-Datei herunterladen**. Du bekommst `puls-probe-JJJJ-MM-TT.json`.
5. Schicke die Datei **an Claude**. Namen, E-Mail-Adressen und GPS-Angaben sind darin schon geschwärzt, aber deine Gesundheitswerte dieses Tages stehen drin. Poste sie nicht öffentlich. Dein Garmin-Schlüssel steht **nicht** darin.
6. Nach der Anpassung startest du **Sync** mit dem Modus **`reparse`**. Er berechnet alles aus den bereits gespeicherten Rohdaten neu, ohne Garmin noch einmal zu fragen.

## Alle Modi des Workflows "Sync" im Überblick

Du wählst den Modus beim Start von Hand (**Actions → Sync → Run workflow → mode**).

| Modus | Was er tut | Wann du ihn brauchst |
|---|---|---|
| `sync` | Normaler Lauf: holt die letzten 3 Tage, setzt den Backfill fort, berechnet | Standard, auch zum Nachholen |
| `backfill` | Wie `sync`, ignoriert aber das Normalfenster der letzten 3 Tage und lädt die Historie weiter | Wenn die Historie noch nicht vollständig ist |
| `rescore` | Berechnet alle Tage neu, ohne Garmin zu fragen | Nach Änderung von Alter, Geschlecht, Maximalpuls, Baseline oder der Konstanten |
| `reparse` | Liest die gespeicherten Rohdaten neu ein und berechnet neu, ohne Garmin zu fragen | Nach einer Anpassung des Parsers |
| `probe` | Schreibt rohe Garmin-Antworten eines Tages in eine Datei (braucht `probe_date`) | Wenn Werte fehlen oder komisch sind |
| `check` | Verbindungstest, nur Häkchen-Zeilen | Nach Änderungen an Secrets oder bei Fehlern |

## Wenn nichts davon hilft

Schicke Claude: (1) die **Fehlermeldung** aus dem Protokoll (sie ist von Schlüsseln bereinigt, prüfe sie trotzdem kurz), (2) was du gerade getan hast und (3) bei Datenproblemen die **Probe-Datei**. Nie: Schlüssel, Passwörter oder Screenshots, auf denen sie sichtbar sind.
