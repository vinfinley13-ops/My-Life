# Puls einrichten: Schritt für Schritt

Diese Anleitung bringt dich von "nichts" zu "Puls läuft auf meinem Handy". Du musst nicht programmieren können. Du musst nur klicken, kopieren und einfügen. Nimm dir etwa **45 Minuten** Zeit und arbeite die Abschnitte der Reihe nach ab.

## So liest du diese Anleitung

- Jeder Abschnitt hat nummerierte Schritte, danach **"Das solltest du jetzt sehen"** und **"Wenn es nicht klappt"**.
- Kästchen `- [ ]` sind zum Abhaken. Auf GitHub sind sie in Dateien nicht anklickbar: Kopiere die Liste in deine Notizen-App oder drucke die Seite aus.
- Platzhalter stehen in GROSSBUCHSTABEN, zum Beispiel `DEIN-NUTZERNAME`. Ersetze sie durch deinen echten Wert. **Echte Schlüssel gehören nie in diese Datei.**
- **Menünamen:** GitHub und Supabase ändern ihre Oberflächen manchmal. Ich nenne die Namen so, wie sie aktuell heißen (Stand November 2026). Sie können leicht abweichen. Wenn ein Eintrag anders heißt, suche den, der **dasselbe tut**; ich beschreibe dazu immer, woran du den richtigen Eintrag erkennst.
- Die Oberflächen von GitHub und Supabase sind in der Regel englisch. Die Begriffe in Anführungszeichen und **fett** musst du also genau so (englisch) suchen.

> **Wichtig vorab: Noch nie live getestet.** Puls wurde gebaut, ohne dass Zugriff auf Garmin, Supabase oder GitHub bestand. Geprüft sind der Python-Teil (mit nachgebauten Garmin-Antworten), die Web-App im Demo-Modus und die SQL-Datei (nur auf Syntax). **Nicht getestet** sind der echte Abruf bei Garmin, die echten Feldnamen in Garmins Antworten (Puls probiert mehrere mögliche Namen), die Anmeldung gegen ein echtes Supabase-Projekt und die Menünamen bei GitHub und Supabase. Rechne damit, dass beim ersten Mal ein oder zwei Werte fehlen oder eine kleine Anpassung brauchen. Starte deshalb nach dem ersten erfolgreichen Sync einmal den Modus **`probe`** (siehe [Fehlersuche](TROUBLESHOOTING.md#so-machst-du-einen-probe-lauf)) und lass die Datei prüfen. Die Scores sind eigene Näherungen, keine WHOOP-Formeln und keine medizinischen Werte.

## Fortschrittsliste

- [ ] 1. Überblick gelesen
- [ ] 2. GitHub-Konto und Repository
- [ ] 3. Supabase-Projekt
- [ ] 4. SQL ausgeführt
- [ ] 5. Benutzer angelegt, Sign-ups gesperrt
- [ ] 6. Schlüssel aus Supabase kopiert
- [ ] 7. Garmin-Personal-API-Key erzeugt
- [ ] 8. GitHub-Secrets angelegt
- [ ] 9. GitHub-Variablen angelegt
- [ ] 10. GitHub Pages aktiviert, Seite online
- [ ] 11. Verbindungstest (`check`) grün
- [ ] 12. Erster Sync gelaufen
- [ ] 13. Einstellungen ausgefüllt, `rescore` gelaufen
- [ ] 14. Auf dem Handy installiert
- [ ] 15. Fehlersuche gelesen (nur bei Bedarf nötig)
- [ ] 16. Wartung verstanden

## Dein Notizzettel

Du sammelst unterwegs ein paar Werte. Lege dir dafür **ein Dokument nur für dich** an, zum Beispiel in einem Passwortmanager oder in einer Notizen-App, die niemand sonst sieht. **Nicht** in einen Chat, nicht in eine E-Mail, nicht in einen Screenshot.

| Was | Woher | Wohin am Ende | Geheim? |
|---|---|---|---|
| Dein GitHub-Nutzername | Abschnitt 2 | in die Adresse deiner Seite | nein |
| Supabase-Datenbankpasswort | Abschnitt 3 | nur aufbewahren, Puls braucht es nicht | **ja** |
| Login (E-Mail und Passwort) für die App | Abschnitt 5 | zum Anmelden in der App | **ja** (Passwort) |
| User-ID (UID, eine lange Zeichenfolge mit Bindestrichen) | Abschnitt 5 | Secret `OWNER_USER_ID` | nein, aber nicht verteilen |
| Project URL | Abschnitt 6 | Secret `SUPABASE_URL` **und** Variable `VITE_SUPABASE_URL` | nein |
| Anon- bzw. Publishable-Key | Abschnitt 6 | Variable `VITE_SUPABASE_ANON_KEY` | nein (öffentlich gedacht) |
| Service-Role- bzw. Secret-Key | Abschnitt 6 | Secret `SUPABASE_SERVICE_ROLE_KEY` | **ja, streng geheim** |
| Garmin-Personal-API-Key | Abschnitt 7 | Secret `GARMIN_PERSONAL_API_KEY` | **ja, streng geheim** |
| Ablaufdatum des Garmin-Keys | Abschnitt 7 | Einstellungen in der App | nein |

---

## 1. Überblick

**Was entsteht?** Eine private Web-App namens **Puls**. Sie holt mehrmals am Tag die Daten deiner Garmin Fenix 8, berechnet daraus Recovery, Strain und Schlafleistung (nach dem Vorbild von WHOOP, aber als eigene Näherung) und zeigt sie dunkel und auf Deutsch an. Auf dem Handy kannst du sie wie eine App installieren.

**Wie hängt das zusammen?**

1. Deine Uhr synchronisiert sich mit Garmin Connect (wie bisher).
2. **GitHub Actions** (ein Zeitplan-Dienst von GitHub) ruft die Daten über Garmins offizielle "Personal API" ab, rechnet sie aus und schreibt sie in die Datenbank.
3. **Supabase** speichert die Daten und übernimmt den Login.
4. **GitHub Pages** liefert die Webseite aus. Sie liest die Daten aus Supabase, nachdem du dich angemeldet hast.

**Zwei Konten, null Kosten.** Du brauchst genau zwei Konten: **GitHub** und **Supabase**. Beide sind in dieser Nutzung kostenlos (0 €). Kein weiterer Dienst, kein eigener Server. Garmin hast du ja schon.

**Zeitbedarf:** etwa 45 Minuten.

**Datenschutz in Kürze:** Der **Code** ist öffentlich (das ist bei kostenlosem GitHub Pages so). Deine **Daten** nicht: Sie liegen in deiner Supabase-Datenbank und sind nur nach Login mit deinem Benutzer lesbar. Die Registrierung für fremde Personen sperrst du in Abschnitt 5. Den Garmin-Schlüssel und den Service-Key legst du ausschließlich als GitHub-Secrets ab, dort sind sie nach dem Speichern nicht mehr lesbar. In den öffentlichen Sync-Logs stehen keine Gesundheitswerte und keine Schlüssel.

**Voraussetzungen:**

- Die Garmin Fenix 8 ist mit der Garmin-Connect-App auf deinem Handy gekoppelt und synchronisiert regelmäßig. Puls kann nur Daten holen, die schon bei Garmin Connect angekommen sind.
- Ein Computer mit Browser (am Handy geht es auch, ist aber umständlich).
- Der gelieferte Puls-Code als Ordner oder ZIP-Datei.

**Erledigt, wenn:**

- [ ] Du weißt, welche zwei Konten du anlegst.
- [ ] Du hast einen sicheren Ort für deine Notizen (Passwortmanager oder private Notizen-App).

---

## 2. GitHub-Konto und Repository

Ein **Repository** (kurz "Repo") ist ein Ordner bei GitHub, der deinen Code enthält.

### 2.1 Konto anlegen

1. Öffne `https://github.com` und klicke auf **Sign up**.
2. Gib E-Mail-Adresse, Passwort und einen **Nutzernamen** ein. Der Nutzername steht später in der Adresse deiner Seite (`https://DEIN-NUTZERNAME.github.io/puls/`). Wähle ihn also so, dass du ihn gern in einer Adresse siehst.
3. Bestätige deine E-Mail-Adresse mit dem Code, den GitHub dir schickt.
4. Wähle den kostenlosen Tarif **Free**.
5. Empfohlen: Schalte die Zwei-Faktor-Authentifizierung ein (in den Kontoeinstellungen unter dem Bereich für Passwort und Sicherheit; der Eintrag heißt etwa "Password and authentication").

### 2.2 Repository erstellen

1. Klicke oben rechts auf das **+** und dann auf **New repository**.
2. **Repository name:** `puls` (klein geschrieben, ohne Leerzeichen). Nutze bitte nicht `DEIN-NUTZERNAME.github.io` als Namen. Seiten mit diesem Sondernamen liegen unter einer anderen Adresse, und dafür ist der Deploy-Workflow nicht eingerichtet.
3. **Visibility:** wähle **Public** (öffentlich). Das ist nötig, damit GitHub Pages kostenlos ist. Keine Sorge, die Daten sind trotzdem nicht öffentlich (siehe Abschnitt 1).
4. Setze **keine** Haken bei "Add a README file", ".gitignore" und "license". Das Repo soll leer starten.
5. Klicke auf **Create repository**.

### 2.3 Code hochladen

Der Ordner, den du bekommen hast, enthält diese Teile: `.github`, `docs`, `supabase`, `sync`, `web` und `README.md`. Alle müssen ins Repo. **Nicht** hochladen: `node_modules` (falls vorhanden) und `web/dist`.

**Weg A: Hochladen im Browser (kein Zusatzprogramm nötig)**

1. Entpacke die ZIP-Datei auf deinem Computer.
2. Auf der Startseite deines leeren Repos klickst du auf den Link **uploading an existing file**. (Später erreichst du das über **Add file** und dann **Upload files**.)
3. Ziehe den **Inhalt** des entpackten Ordners in das Browserfenster (also die Ordner `.github`, `docs`, `supabase`, `sync`, `web` und die Datei `README.md`, nicht den äußeren Ordner selbst).
4. GitHub erlaubt aktuell höchstens **100 Dateien pro Upload** (kann sich ändern). Hat der Code mehr, lade in Portionen hoch: zuerst `.github`, dann `supabase` und `docs`, dann `sync`, dann `web` (Ordner für Ordner, bei vielen Dateien in Teilen) und zuletzt `README.md`. Nach jeder Portion unten auf **Commit changes** klicken (mit der Option, direkt auf den Branch **main** zu committen).
5. Der Ordner `.github` beginnt mit einem Punkt und ist deshalb auf manchen Computern **versteckt**. Auf einem Mac zeigst du ihn im Finder mit der Tastenkombination `Cmd` + `Shift` + `.` an, unter Windows im Explorer über **Ansicht** und **Ausgeblendete Elemente**.

**Weg B: Mit Git (wenn du Git schon benutzt)**

```
cd PFAD-ZUM-PULS-ORDNER
git init -b main
git add .
git commit -m "Erste Version"
git remote add origin https://github.com/DEIN-NUTZERNAME/puls.git
git push -u origin main
```

GitHub akzeptiert dabei kein normales Passwort mehr. Melde dich über **GitHub Desktop**, die GitHub-CLI oder einen "Personal Access Token" an.

### 2.4 Actions aktivieren

1. Klicke im Repo oben auf den Reiter **Actions**.
2. In einem neuen eigenen Repo ist Actions meistens schon an. Erscheint ein gelber Hinweis mit einem Knopf wie **I understand my workflows, go ahead and enable them**, klicke darauf.
3. Prüfe zur Sicherheit: **Settings** (Reiter oben im Repo) → in der linken Leiste **Actions** → **General** → bei **Actions permissions** sollte **Allow all actions and reusable workflows** ausgewählt sein → **Save**.

### Das solltest du jetzt sehen

- Im Reiter **Code** liegen die Ordner `.github`, `docs`, `supabase`, `sync`, `web` und die Datei `README.md`. In `web` liegt eine Datei `package-lock.json`.
- Im Reiter **Actions** siehst du in der linken Leiste die Workflows **Sync** und **Deploy**.
- Direkt nach dem Hochladen startet **Deploy** vielleicht von selbst und wird **rot** (fehlgeschlagen). Das ist an dieser Stelle normal, denn Pages ist noch nicht eingerichtet. Ebenso kann ein früher **Sync**-Lauf rot werden, solange die Secrets fehlen. Du erledigst das in den Abschnitten 8 bis 10. Rote Läufe lösen eine E-Mail von GitHub aus, die kannst du jetzt ignorieren.

### Wenn es nicht klappt

- **Die Ordner fehlen oder `.github` fehlt:** Der Upload hat versteckte Ordner übersprungen. Zeige versteckte Dateien an (siehe oben) und lade `.github` einzeln hoch. Ohne `.github` gibt es die Workflows **Sync** und **Deploy** nicht.
- **Im Reiter Actions fehlen die Workflows:** Prüfe, ob in `.github/workflows` die Dateien `sync.yml` und `deploy.yml` liegen und ob der Branch `main` heißt (nicht `master`). Der Branch-Name steht links oben im Reiter **Code**.
- **Upload bricht ab oder ist zu groß:** In kleineren Portionen hochladen, `node_modules` weglassen.

**Erledigt, wenn:**

- [ ] GitHub-Konto vorhanden, Nutzername notiert.
- [ ] Repo `puls` ist **Public**, der Branch heißt `main`.
- [ ] Alle Ordner (inklusive `.github` und `web/package-lock.json`) sind hochgeladen.
- [ ] Im Reiter Actions sind die Workflows **Sync** und **Deploy** sichtbar.

---

## 3. Supabase-Projekt

**Supabase** ist deine Datenbank mit Login.

1. Öffne `https://supabase.com` und klicke auf **Start your project** (oder **Sign in**, wenn du schon ein Konto hast). Am einfachsten meldest du dich mit **Continue with GitHub** an, dann musst du dir kein weiteres Passwort merken.
2. Falls Supabase nach einer **Organization** fragt: Lege eine neue an (Name egal, zum Beispiel dein Name) und wähle den Tarif **Free**.
3. Klicke auf **New project**.
4. Fülle das Formular aus:
   - **Name:** `puls`
   - **Database Password:** Klicke auf **Generate a password** (falls vorhanden) oder denke dir ein langes Passwort aus. **Speichere es sofort in deinem Notizzettel.** Puls benutzt es nicht direkt, aber Supabase zeigt es später nicht mehr an.
   - **Region:** **Central EU (Frankfurt)** (technischer Name `eu-central-1`). Das ist von Deutschland aus am nächsten.
5. Klicke auf **Create new project** und warte 1 bis 2 Minuten, bis die Einrichtung fertig ist.

### Das solltest du jetzt sehen

- Du bist im **Projekt-Dashboard** von `puls`. Links ist eine Seitenleiste mit Einträgen wie **Table Editor**, **SQL Editor**, **Authentication**. Oben steht der Projektname.

### Wenn es nicht klappt

- **Das Projekt bleibt lange bei "Setting up":** Warte ein paar Minuten und lade die Seite neu. Wenn es nach 10 Minuten noch hängt, lege ein neues Projekt an.
- **Frankfurt wird nicht angeboten:** Wähle die nächstgelegene Region in Europa. Das geht auch, nur die Antwortzeiten ändern sich minimal.
- **Du erreichst die Gratis-Grenze für Projekte:** Das Free-Konto erlaubt nur wenige aktive Projekte. Pausiere oder lösche ein altes Projekt.

**Erledigt, wenn:**

- [ ] Supabase-Konto vorhanden.
- [ ] Projekt `puls` ist erstellt.
- [ ] Datenbankpasswort liegt im Notizzettel.

---

## 4. SQL ausführen

Das SQL ist ein Skript, das alle Tabellen (insgesamt 12) und die Zugriffsregeln anlegt. Du führst es einmal aus. Es ist so geschrieben, dass du es **gefahrlos nochmal ausführen** kannst.

1. Öffne in GitHub dein Repo → Ordner `supabase` → Datei `schema.sql`.
2. Klicke oben rechts über dem Dateiinhalt auf das Symbol **Copy raw file** (zwei übereinander liegende Rechtecke). Damit ist der ganze Inhalt in der Zwischenablage.
3. Wechsle zu Supabase und klicke in der linken Seitenleiste auf **SQL Editor**.
4. Klicke auf **New query** (oder auf das **+**, je nach Oberfläche), und füge den Text mit `Strg` + `V` (Mac: `Cmd` + `V`) ein.
5. Klicke unten rechts auf **Run** (oder `Strg` + `Enter`).
6. Fragt Supabase mit einem Warnfenster nach (zum Beispiel wegen "destructive operations" oder weil Tabellen ohne RLS auffallen könnten): Das Skript enthält absichtlich `drop policy if exists` (löscht nur die eigenen Zugriffsregeln, um sie sauber neu anzulegen) und schaltet Row Level Security selbst ein. Bestätige mit dem Knopf, der die Abfrage trotzdem ausführt.

### Das solltest du jetzt sehen

- Unter dem Editor erscheint eine Erfolgsmeldung, in der Regel **Success. No rows returned**.
- Klicke links auf **Table Editor**. Dort listet Supabase **12 Tabellen**: `settings`, `daily_metrics`, `intraday_series`, `activities`, `journal_questions`, `journal_entries`, `journal_impacts`, `events`, `sync_runs`, `sync_state`, `raw_payloads`, `probe_dumps`.
- **RLS** (Row Level Security, die Zugriffsregeln pro Tabelle) ist bei **allen 12** eingeschaltet: Bei keiner Tabelle steht eine Warnung wie "RLS disabled" oder "Unrestricted". Zur sicheren Kontrolle führst du im SQL Editor diese Abfrage aus:

```sql
select tablename, rowsecurity from pg_tables where schemaname = 'public' order by tablename;
```

Du bekommst 12 Zeilen, in der Spalte `rowsecurity` steht überall `true`.

### Wenn es nicht klappt

- **Fehlermeldung, die mit `ERROR:` beginnt:** Kopiere den Text **nicht** in öffentliche Chats, sondern schicke ihn direkt an Claude. Meist hilft es, das Skript noch einmal ganz zu kopieren (es fehlte ein Teil) und erneut **Run** zu klicken.
- **Nur weniger als 12 Tabellen:** Das Skript wurde nicht vollständig kopiert. Mit **Copy raw file** noch einmal komplett einfügen und ausführen. Wiederholen schadet nicht.
- **Du findest "Copy raw file" nicht:** Klicke in GitHub oben über dem Dateiinhalt auf **Raw**, markiere mit `Strg` + `A` alles und kopiere mit `Strg` + `C`.

**Erledigt, wenn:**

- [ ] SQL lief ohne Fehler.
- [ ] Im Table Editor stehen 12 Tabellen.
- [ ] RLS ist bei allen aktiv (Kontroll-Abfrage zeigt 12 Mal `true`).

---

## 5. Benutzer anlegen und Sign-ups sperren

Puls ist nur für dich. Du legst deshalb **einen** Benutzer selbst an und verbietest jede weitere Anmeldung.

### 5.1 Benutzer anlegen

1. Klicke links in Supabase auf **Authentication**, dann auf **Users**.
2. Klicke auf **Add user** und dann auf **Create new user**.
3. Trage deine **E-Mail-Adresse** und ein **starkes Passwort** ein. Das Passwort benutzt du später zum Anmelden in der App. Speichere beides im Notizzettel.
4. Setze den Haken bei **Auto Confirm User** (die Option heißt sinngemäß "Auto confirm"). Dann musst du keine Bestätigungs-Mail anklicken.
5. Klicke auf **Create user**.
6. **User-ID kopieren:** Dein Benutzer steht jetzt in der Liste. Die **UID** ist eine lange Zeichenfolge wie `0a1b2c3d-...-...` (UUID). Du siehst sie in der Spalte **UID**, oder öffne die Zeile, dann steht sie als **User UID** im Detailfenster mit Kopier-Symbol. Kopiere sie in den Notizzettel. Sie wird später das Secret `OWNER_USER_ID`.

### 5.2 Sign-ups sperren

1. Klicke in der linken Leiste auf **Authentication** und dann im Untermenü auf **Sign In / Providers** (in älteren Oberflächen heißt der Eintrag **Providers**).
2. Suche den Schalter **Allow new users to sign up**. Er steht oben im Bereich **User Signups** oder in den Einstellungen des Providers **Email**.
3. Schalte ihn **aus**.
4. Klicke auf **Save changes**.

**Wichtig:** Schalte **nicht** den Provider **Email** selbst aus. Dann könntest auch du dich nicht mehr anmelden. Es soll nur das **Registrieren neuer Personen** gesperrt sein.

### Das solltest du jetzt sehen

- Unter **Authentication → Users** steht genau **ein** Benutzer mit deiner E-Mail-Adresse. Sein Status ist bestätigt (kein "Waiting for verification").
- Der Schalter **Allow new users to sign up** steht auf **aus**.

### Wenn es nicht klappt

- **"Add user" ist grau oder fehlt:** Du bist vielleicht nicht im richtigen Projekt (oben links prüfen) oder die Seite hat sich geändert. Suche auf der Seite **Users** nach einem Knopf, mit dem du einen Benutzer manuell anlegst.
- **Der Schalter "Allow new users to sign up" ist nicht zu finden:** Suche unter **Authentication** nach einer Einstellung zu **User Signups** oder "Sign-ups". Erkennbar ist sie daran, dass sie die Registrierung neuer Benutzer an- oder ausschaltet.
- **Benutzer steht auf "Waiting for verification":** Du hast den Haken bei Auto Confirm vergessen. Lösche den Benutzer in der Liste (Menü an der Zeile) und lege ihn neu an. Dann hat er eine neue UID, die du neu kopierst.

**Erledigt, wenn:**

- [ ] Ein Benutzer ist angelegt und bestätigt.
- [ ] E-Mail und Passwort stehen im Notizzettel.
- [ ] UID ist im Notizzettel.
- [ ] Sign-ups sind gesperrt, Provider Email ist weiter an.

---

## 6. Schlüssel aus Supabase

Du brauchst jetzt **drei Dinge** aus Supabase: die Adresse deines Projekts und zwei Schlüssel. Zwei davon sind harmlos, einer ist **streng geheim**.

### 6.1 Welcher Wert gehört wohin?

| Wert | So sieht er aus | Öffentlich? | Gehört in |
|---|---|---|---|
| **Project URL** | `https://IRGENDEINE-KENNUNG.supabase.co` | ja | Secret `SUPABASE_URL` **und** Variable `VITE_SUPABASE_URL` |
| **Publishable Key** (alte Bezeichnung: **anon** public key) | beginnt mit `sb_publishable_` (alt: `eyJ...`) | ja, absichtlich öffentlich | Variable `VITE_SUPABASE_ANON_KEY` |
| **Secret Key** (alte Bezeichnung: **service_role** key) | beginnt mit `sb_secret_` (alt: `eyJ...`) | **nein, streng geheim** | Secret `SUPABASE_SERVICE_ROLE_KEY` |

**Warum ist der erste Schlüssel öffentlich?** Er steckt am Ende im Code der Webseite, das ist bei Supabase so gedacht. Er allein öffnet keine Daten: Die Zugriffsregeln (RLS aus Abschnitt 4) lassen nur den angemeldeten Besitzer (dich) lesen.

**Warum ist der zweite Schlüssel geheim?** Er **umgeht alle Zugriffsregeln**. Wer ihn hat, kann alle Daten lesen und löschen. Er darf **niemals** in eine Variable, in den Code, in einen Chat oder auf einen Screenshot. Er gehört nur in das GitHub-**Secret**.

### 6.2 Werte finden

1. **Project URL:** Klicke oben im Projekt auf den Knopf **Connect**. Dort steht die URL. Alternativ: **Project Settings** (Zahnrad unten links) → **Data API** (in älteren Oberflächen **API**) → **Project URL**. Kopiere die Adresse **ohne** `/rest/v1` und ohne Schrägstrich am Ende.
2. **Schlüssel:** **Project Settings** (Zahnrad) → **API Keys**. Dort gibt es zwei Varianten, je nach Alter deines Projekts:
   - **Neu:** Reiter **Publishable and secret API keys**. Du kopierst den Publishable Key (`sb_publishable_...`) und den Secret Key (`sb_secret_...`). Der Secret Key ist zunächst verdeckt; es gibt einen Knopf zum Anzeigen oder Kopieren.
   - **Alt (Legacy):** Reiter **Legacy anon, service_role API keys**. Du kopierst den `anon`-Schlüssel und den `service_role`-Schlüssel (beide beginnen mit `eyJ`).

**Welche Variante nimmst du?** Nimm die **neue**, solange sie angezeigt wird, denn Supabase hat angekündigt, die alte Variante Anfang 2027 abzulösen. Bleibe bei **einem** Paar und mische die Varianten nicht. Puls ist für beide Varianten gebaut. Der Verbindungstest in Abschnitt 11 zeigt, ob deine Wahl funktioniert. Meldet er einen Fehler bei Supabase, probiere das andere Paar.

3. Kopiere jeden Wert **einzeln** in deinen Notizzettel. Achte darauf, dass kein Leerzeichen oder Zeilenumbruch mitkopiert wird.

### Das solltest du jetzt sehen

- Im Notizzettel stehen: Project URL, Publishable/anon Key, Secret/service_role Key.

### Wenn es nicht klappt

- **Du findest "API Keys" nicht:** Klicke auf das Zahnrad **Project Settings**. Der gesuchte Eintrag zeigt dir Schlüssel mit den Namen "publishable", "secret" oder "anon", "service_role".
- **Der Secret Key ist nur teilweise sichtbar:** Das ist Absicht. Nutze den Knopf zum Anzeigen oder Kopieren. Kopierst du nur den sichtbaren Teil, funktioniert er später nicht.
- **Du hast den geheimen Schlüssel versehentlich irgendwo gepostet:** Erzeuge in Supabase einen neuen Secret Key, schalte den alten ab und ersetze das Secret in GitHub (siehe Abschnitt 16).

**Erledigt, wenn:**

- [ ] Project URL im Notizzettel.
- [ ] Publishable/anon Key im Notizzettel.
- [ ] Secret/service_role Key im Notizzettel (nirgends sonst).

---

## 7. Garmin-Personal-API-Key

Mit diesem Schlüssel darf Puls **lesend** deine eigenen Garmin-Daten abrufen. Ändern kann er nichts.

**Sicherheitsregel:** Der Schlüssel gehört **nie** in einen Chat (auch nicht an Claude), nie in einen Screenshot und nie in den Code. Er kommt nur in das GitHub-Secret `GARMIN_PERSONAL_API_KEY` (Abschnitt 8).

1. Melde dich im Browser bei **Garmin Connect** an (mit dem Garmin-Konto, in dem deine Fenix 8 liegt).
2. Öffne diese Adresse: `https://connect.garmin.com/app/settings/personalApiToken`
3. Erzeuge dort einen neuen Schlüssel. Der Knopf dafür trägt je nach Seite einen Namen wie "Erzeugen" oder "Generate".
4. Wähle als **Laufzeit** **1 Jahr** (es gibt 30, 90, 180 Tage oder 1 Jahr; 1 Jahr bedeutet am wenigsten Aufwand).
5. **Kopiere den Schlüssel sofort.** Garmin zeigt ihn nur **einmal** an. Lass dazu am besten das Garmin-Fenster offen und gehe in einem zweiten Tab direkt zu Abschnitt 8, oder lege ihn kurz im Passwortmanager ab.
6. **Notiere das Ablaufdatum** (heutiges Datum plus Laufzeit) im Notizzettel. Du trägst es später in der App ein, damit sie dich rechtzeitig erinnert.

**Gut zu wissen:** Der Schlüssel läuft nach spätestens einem Jahr ab. Garmin schickt etwa eine Woche vorher eine E-Mail, und Puls zeigt 14 Tage vorher ein Banner (siehe Abschnitt 16). Dieser Zugang ist nur für deine eigenen Daten gedacht, nicht für Apps mit mehreren Nutzern. Genau so verwendest du ihn.

### Das solltest du jetzt sehen

- Garmin zeigt dir einen langen Schlüssel, den du kopiert hast, und ein Ablaufdatum.

### Wenn es nicht klappt

- **Die Seite lädt nicht oder verlangt eine Anmeldung:** Melde dich zuerst auf `https://connect.garmin.com` an und öffne die Adresse dann noch einmal.
- **Die Seite sieht anders aus oder die Funktion fehlt:** Garmin ändert solche Seiten. Suche im Garmin-Connect-Konto (Einstellungen) nach "Personal API" oder "API-Schlüssel". Findest du nichts, sag Claude Bescheid, ohne einen Schlüssel zu schicken.
- **Du hast den Schlüssel nicht mehr:** Er lässt sich nicht erneut anzeigen. Erzeuge einen neuen.

**Erledigt, wenn:**

- [ ] Schlüssel erzeugt, Laufzeit 1 Jahr.
- [ ] Schlüssel liegt kurz im Passwortmanager oder ist noch im offenen Fenster.
- [ ] Ablaufdatum notiert.

---

## 8. GitHub-Secrets

**Secrets** sind verschlüsselte Werte in deinem Repo. Nach dem Speichern kann sie niemand mehr lesen, auch du nicht (du kannst sie nur überschreiben). Der Sync-Job bekommt sie beim Lauf.

### Vier Secrets anlegen

1. Öffne dein Repo auf GitHub und klicke oben auf **Settings**.
2. Klicke in der linken Leiste auf **Secrets and variables** und dann auf **Actions**.
3. Du bist im Reiter **Secrets**. Klicke auf **New repository secret**.
4. Trage **Name** und **Secret** ein und klicke auf **Add secret**. Wiederhole das für alle vier:

| Name (genau so, nur Großbuchstaben) | Wert |
|---|---|
| `GARMIN_PERSONAL_API_KEY` | der Garmin-Schlüssel aus Abschnitt 7 |
| `SUPABASE_URL` | die Project URL aus Abschnitt 6 |
| `SUPABASE_SERVICE_ROLE_KEY` | der **Secret/service_role Key** aus Abschnitt 6 |
| `OWNER_USER_ID` | die UID deines Benutzers aus Abschnitt 5 |

Im Formular trägst du als **Secret** deinen **echten** Wert ein, nie das Wort `DEIN-SCHLÜSSEL-HIER` (das ist hier nur ein Platzhalter).

Achte bei jedem Eintrag auf:

- Der **Name** muss exakt stimmen (Unterstriche, Großbuchstaben, keine Leerzeichen).
- Beim **Wert** darf kein Leerzeichen und kein Zeilenumbruch davor oder dahinter stehen. Kein Anführungszeichen.
- Die Secrets gehören unter **Repository secrets**. Der Reiter **Dependabot** und die Bereiche "Environment secrets" sind nicht gemeint.

### Das solltest du jetzt sehen

- Im Reiter **Secrets** unter **Repository secrets** stehen genau diese vier Namen mit einem Datum ("Updated ... ago"). Die Werte sind nie sichtbar.

### Wenn es nicht klappt

- **Du siehst "Secrets and variables" nicht:** Du bist nicht in den Repo-Einstellungen, sondern in deinen Kontoeinstellungen. Gehe ins Repo und klicke dort oben auf **Settings**. Du musst Besitzer des Repos sein.
- **Du hast dich bei einem Wert vertippt:** Klicke beim Secret auf das Stift-Symbol (Update), füge den Wert neu ein und speichere.
- **Du willst einen Wert prüfen:** Das geht nicht, nur überschreiben. Der Verbindungstest in Abschnitt 11 zeigt dir, welcher Wert falsch ist.

**Erledigt, wenn:**

- [ ] `GARMIN_PERSONAL_API_KEY` angelegt.
- [ ] `SUPABASE_URL` angelegt.
- [ ] `SUPABASE_SERVICE_ROLE_KEY` angelegt.
- [ ] `OWNER_USER_ID` angelegt.

---

## 9. GitHub-Variablen

**Variablen** sind Werte, die **nicht geheim** sein müssen. Die Webseite braucht sie beim Bauen, um ihre Supabase-Datenbank zu finden.

1. Du bist weiter unter **Settings → Secrets and variables → Actions**. Klicke jetzt auf den Reiter **Variables**.
2. Klicke auf **New repository variable**.
3. Lege zwei Variablen an (Name und **Value**, dann **Add variable**):

| Name | Wert |
|---|---|
| `VITE_SUPABASE_URL` | dieselbe Project URL wie bei `SUPABASE_URL` |
| `VITE_SUPABASE_ANON_KEY` | der **Publishable/anon Key** aus Abschnitt 6 (der öffentliche!) |

**Achtung, häufiger Fehler:** In `VITE_SUPABASE_ANON_KEY` kommt der **öffentliche** Schlüssel (publishable oder anon). Der geheime Schlüssel (secret oder service_role) darf **nie** in eine Variable, denn Variablen landen im öffentlichen Code der Seite.

### Das solltest du jetzt sehen

- Im Reiter **Variables** stehen zwei Einträge mit sichtbaren Werten: `VITE_SUPABASE_URL` und `VITE_SUPABASE_ANON_KEY`.

### Wenn es nicht klappt

- **Der Reiter "Variables" fehlt:** Prüfe, ob du unter **Actions** (nicht unter "Codespaces" oder "Dependabot") bist.
- **Die Seite zeigt später "Konfiguration fehlt":** Ein Name ist falsch geschrieben oder eine Variable fehlt. Variablen wirken erst beim **nächsten Deploy**. Starte "Deploy" in Abschnitt 10 neu.

**Erledigt, wenn:**

- [ ] `VITE_SUPABASE_URL` angelegt.
- [ ] `VITE_SUPABASE_ANON_KEY` angelegt (der öffentliche Schlüssel, nicht der geheime).

---

## 10. GitHub Pages aktivieren

**GitHub Pages** macht aus deinem Code eine Webseite.

1. Im Repo: **Settings** → in der linken Leiste **Pages** (im Bereich "Code and automation" bzw. "Code, planning, and automation").
2. Unter **Build and deployment** stellst du bei **Source** auf **GitHub Actions** (nicht "Deploy from a branch"). Das speichert sich meist von selbst.
3. Klicke oben auf den Reiter **Actions**, links auf **Deploy** und rechts auf **Run workflow**. Im kleinen Fenster lässt du den Branch auf `main` und klickst den grünen Knopf **Run workflow**.
4. Warte 1 bis 3 Minuten. Der Lauf erscheint in der Liste, erst mit einem gelben Punkt (läuft), dann mit einem grünen Haken (fertig).
5. **Adresse notieren:** Sie lautet `https://DEIN-NUTZERNAME.github.io/puls/`. Du findest sie auch unter **Settings → Pages** ("Your site is live at ...") und im Lauf **Deploy** beim Job `deploy`.
6. Öffne die Adresse im Browser.

### Das solltest du jetzt sehen

- Eine dunkle Anmeldeseite mit dem Logo **Puls**, Feldern für E-Mail und Passwort und dem Knopf **Anmelden**.
- Zum Testen ohne Login: Klicke auf **Demo ansehen** (oder hänge an die Adresse `?demo` an). Du siehst die App mit Beispieldaten und dem Banner "Demo-Modus – Beispieldaten, keine echten Werte". So weißt du, dass die Seite grundsätzlich funktioniert.
- Wichtig: Die Adresse mit `https://...github.io/puls/` ist ohne Anmeldung für alle sichtbar, aber nur die Anmeldeseite. Echte Daten gibt es nur nach Login.

### Wenn es nicht klappt

- **Der Deploy-Lauf ist rot:** Öffne den Lauf und klicke auf den roten Job. Steht dort etwas wie "Pages not enabled" oder "Get Pages site failed", war **Source** noch nicht auf **GitHub Actions** (Schritt 2) und du startest den Lauf noch einmal. Steht dort ein Fehler bei `npm ci`, fehlt vermutlich `web/package-lock.json` im Upload (Abschnitt 2). Bei anderen Fehlern: Lauf-Seite an Claude schicken (die Deploy-Logs enthalten keine Geheimnisse).
- **Die Adresse zeigt 404 oder eine leere Seite:** Siehe Abschnitt 15 (Fehlersuche). Meistens stimmt der Repo-Name in der Adresse nicht oder der Deploy ist noch nicht grün.
- **Auf der Anmeldeseite steht "Konfiguration fehlt":** Die Variablen aus Abschnitt 9 fehlten beim Bauen. Lege sie an (oder korrigiere sie) und starte **Deploy** erneut.
- **Du hast den Repo-Namen nach dem Deploy geändert:** Die Adresse ändert sich mit. Starte **Deploy** erneut.

**Erledigt, wenn:**

- [ ] Pages-Source steht auf **GitHub Actions**.
- [ ] Der Lauf **Deploy** ist grün.
- [ ] Die Adresse ist notiert und zeigt die Anmeldeseite.
- [ ] Der Demo-Modus funktioniert.

---

## 11. Verbindungstest

Jetzt prüfst du, ob alles zusammenpasst: Garmin, Supabase, Secrets.

1. Im Repo: **Actions** → links **Sync** → rechts **Run workflow**.
2. Wähle bei **mode** den Eintrag **`check`**. (Das Feld `probe_date` bleibt leer.)
3. Klicke auf den grünen Knopf **Run workflow**.
4. Warte, bis der neue Lauf erscheint, und klicke ihn an. Dann klicke links auf den Job **sync** und öffne den Schritt, dessen Name mit **Sync ausführen** beginnt (ein Klick auf den Pfeil klappt das Log auf).

### Das solltest du jetzt sehen

Im Log stehen kurze Zeilen mit Häkchen. Der Lauf ist **grün**, wenn alles in Ordnung ist. Die Zeilen bedeuten der Reihe nach:

| Prüfung | Bedeutet |
|---|---|
| 1 | Alle vier Secrets sind vorhanden (die Werte werden nie angezeigt) |
| 2 | Garmin hat einen Zugangs-Token ausgestellt, mit Uhrzeit, wie lange er gilt |
| 3 | Garmin antwortet auf die Abfrage deiner Profil-Einstellungen |
| 4 | Garmin liefert die Tageszusammenfassung für heute |
| 5 | Supabase ist erreichbar und alle 12 Tabellen existieren |
| 6 | Deine `OWNER_USER_ID` gibt es in Supabase |
| 7 | Hinweis zum Garmin-Ablaufdatum (kommt, solange du es noch nicht in der App eingetragen hast, das ist jetzt normal) |

### Wenn es nicht klappt

| Prüfung schlägt fehl bei | Wahrscheinliche Ursache | Lösung |
|---|---|---|
| 1 | Ein Secret fehlt oder ist falsch benannt | Namen in Abschnitt 8 prüfen (Großschreibung, Unterstriche) |
| 2 oder 3 oder 4 | Garmin-Schlüssel falsch kopiert oder abgelaufen, oder Garmin hat gerade ein Problem | Neuen Schlüssel erzeugen (Abschnitt 7), Secret ersetzen, erneut `check` |
| 5 | Falsche Supabase-URL oder falscher Schlüssel, SQL nicht ausgeführt, Projekt pausiert | URL und `SUPABASE_SERVICE_ROLE_KEY` prüfen; bei neuen Schlüsseln das andere Paar probieren (Abschnitt 6); SQL aus Abschnitt 4 erneut ausführen; im Supabase-Dashboard prüfen, ob das Projekt pausiert ist |
| 6 | `OWNER_USER_ID` falsch (zum Beispiel aus einem gelöschten Benutzer) | UID in Authentication → Users erneut kopieren und Secret ersetzen |

Weitere Hilfen: Abschnitt 15 und [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

**Erledigt, wenn:**

- [ ] Der Lauf `check` ist grün.
- [ ] Die Prüfungen 1 bis 6 haben Häkchen.

---

## 12. Erster Sync

Jetzt holt Puls zum ersten Mal deine Daten (und die Historie).

1. **Actions** → **Sync** → **Run workflow** → bei **mode** den Eintrag **`sync`** wählen → **Run workflow**.
2. Klicke den Lauf an. Er kann **einige Minuten bis zu einer halben Stunde** dauern, denn Puls lädt die Historie rückwärts in Blöcken von 31 Tagen und macht kleine Pausen, damit Garmin nicht bremst.
3. Öffne währenddessen deine Seite, melde dich an (E-Mail und Passwort aus Abschnitt 5) und gehe auf **Mehr → Einstellungen → Sync-Status** (am Computer: **Einstellungen** in der Seitenleiste).

**Wie die Historie geladen wird (Backfill):** Der erste Lauf holt Daten **rückwärts** in 31-Tage-Blöcken, höchstens 3 Jahre weit, und hört auf, wenn zwei Blöcke hintereinander leer sind (dann gibt es nichts Älteres). Pro Lauf macht Puls höchstens 600 Garmin-Abfragen oder 20 Minuten, damit Garmin nicht überlastet wird. Das reicht oft nicht für alles. **Das ist normal:** Der nächste Lauf macht an derselben Stelle weiter. Die Tagesdetails (Herzfrequenz-Verlauf, genauer Schlaf) lädt Puls zuerst für die letzten 45 Tage, danach pro Lauf 30 weitere Tage rückwärts.

Du musst dafür nichts tun: Der Zeitplan startet Sync automatisch 6-mal am Tag (etwa um 6:41, 8:41, 11:41, 15:41, 19:41 und 23:41 Uhr deutscher Winterzeit, im Sommer eine Stunde später; GitHub kann sich um einige Minuten verspäten). Wenn du schneller sein willst, starte `sync` einfach mehrmals nacheinander von Hand, immer erst wenn der vorherige Lauf fertig ist.

### Das solltest du jetzt sehen

- Der Lauf `sync` endet **grün**.
- In der App unter **Einstellungen → Sync-Status**: der **letzte erfolgreiche Sync** ("vor ... Min."), eine Liste der letzten Läufe mit ihrem Status und der **Backfill-Fortschritt** (das älteste Datum, das bisher abgefragt wurde, es wandert mit jedem Lauf weiter in die Vergangenheit).
- Auf **Heute** erscheinen die ersten Werte, sobald Garmin sie geliefert hat. Die **Recovery** erscheint, sobald mindestens 4 Tage Daten da sind, und trägt bis zum 7. Tag den Chip "vorläufig".
- Wenn der Backfill-Fortschritt nach weiteren Läufen nicht mehr weiter zurückgeht, ist die Historie vollständig geladen.

Mögliche Laufstatus in der Liste:

| Status | Bedeutung | Was tun? |
|---|---|---|
| success | alles gut | nichts |
| partial | ein Teil der Abfragen ist ausgefallen oder das Limit pro Lauf war erreicht | nichts, der nächste Lauf macht weiter |
| rate_limited | Garmin hat gebremst (Fehler 429), Puls hat bewusst aufgehört | nichts tun, nicht wiederholen, der nächste Lauf macht weiter |
| auth_error | Garmin-Schlüssel ungültig oder abgelaufen | Abschnitt 16, neuen Schlüssel erzeugen |
| failed | unerwarteter Fehler, zum Beispiel bei Supabase | Log ansehen, Abschnitt 15 |

Die sechs Modi des Workflows **Sync**, die du beim Start von Hand im Feld **mode** wählen kannst:

| Modus | Was er tut | Wann du ihn brauchst |
|---|---|---|
| `sync` | Normaler Lauf: holt die letzten 3 Tage und setzt das Laden der Historie fort | Standard (Abschnitt 12) |
| `backfill` | Wie `sync`, ignoriert aber das Normalfenster und lädt die Historie weiter | Wenn die Historie noch nicht vollständig ist |
| `rescore` | Berechnet alle Tage neu, ohne Garmin zu fragen | Nach geänderten Einstellungen (Abschnitt 13) |
| `reparse` | Liest die gespeicherten Rohdaten neu ein und berechnet neu, ohne Garmin zu fragen | Nach einer Parser-Anpassung (Abschnitt 15) |
| `probe` | Schreibt rohe Garmin-Antworten eines Tages in eine Datei (braucht `probe_date`) | Wenn Werte fehlen (Abschnitt 15) |
| `check` | Verbindungstest | Abschnitt 11, nach Änderungen an Secrets |

### Wenn es nicht klappt

- **Die App zeigt "Noch keine Daten":** Der Sync ist noch nicht (erfolgreich) gelaufen. Sieh unter **Actions** nach, ob er grün ist, und öffne die App neu.
- **Der Lauf ist rot:** Öffne ihn und lies die Meldung im Log. Sie ist auf Deutsch und nennt den Grund (zum Beispiel fehlendes Secret oder ungültiger Garmin-Key). Siehe Abschnitt 15.
- **Werte fehlen oder sehen komisch aus:** Die genauen Garmin-Datenfelder sind nicht öffentlich dokumentiert, Puls rät sie. Dafür gibt es den Modus **`probe`** (Abschnitt 15).
- **Die Uhr hat lange nicht synchronisiert:** Öffne die Garmin-Connect-App auf dem Handy, damit sie sich synchronisiert, und starte danach `sync` noch einmal.

**Erledigt, wenn:**

- [ ] Ein `sync`-Lauf ist grün.
- [ ] In der App stehen Daten.
- [ ] Du hast einmal den Modus `probe` für einen Tag mit Daten gestartet (Abschnitt 15) und geprüft, ob Schlaf, HRV und Herzfrequenz wirklich ankommen.
- [ ] Du hast den Sync-Status in den Einstellungen gefunden.

---

## 13. Seite öffnen und einrichten

1. Öffne deine Adresse `https://DEIN-NUTZERNAME.github.io/puls/` und melde dich an.
2. Gehe auf **Mehr → Einstellungen** (am Computer: **Einstellungen** in der Seitenleiste) und fülle aus:

| Einstellung | Was du einträgst |
|---|---|
| **Alter** | dein Alter (für die Schätzung des Maximalpulses und das Healthspan-Alter) |
| **Geschlecht** | Auswahl, sie bestimmt nur eine Konstante in der Strain-Formel |
| **Maximale Herzfrequenz** | wenn du sie kennst, sonst **leer lassen** (dann nimmt Puls Garmins Wert oder schätzt sie) |
| **Grundschlafbedarf** | Stunden und Minuten, zum Beispiel 8:00 (erlaubt sind 6:00 bis 10:00) |
| **Weckzeiten** | typische Zeit an Werktagen und am Wochenende, damit der Schlafplaner die Bettzeit ausrechnen kann |
| **Schlafziel** | 100 %, 85 % oder 70 % |
| **Baseline-Fenster** | 14 Tage (Standard) oder 30 Tage |
| **Ablaufdatum Garmin-Key** | das Datum aus Abschnitt 7 |

3. Speichere die Einstellungen.
4. **Danach einmal `rescore` starten:** In GitHub **Actions → Sync → Run workflow** → bei **mode** den Eintrag **`rescore`** wählen → **Run workflow**. Damit rechnet Puls alle Tage mit deinen Einstellungen neu, ohne Garmin noch einmal zu fragen.

**Merke:** Änderungen an Alter, Geschlecht, Max-Herzfrequenz und Baseline wirken ab dem nächsten Sync für **neue** Tage. Für alte Tage startest du jedes Mal `rescore`. Die Hinweise zu den Zahlen findest du in [SCORING.md](SCORING.md).

### Das solltest du jetzt sehen

- Bei **Ablaufdatum Garmin-Key** steht die Restlaufzeit, zum Beispiel "noch 365 Tage".
- Nach `rescore` (grüner Lauf) zeigt **Heute** die Werte mit deinen Einstellungen. Wenn du das Baseline-Fenster oder den Maximalpuls geändert hast, können sich Zahlen leicht verschieben.
- Auf der Coaching-Seite erscheint eine Bettzeit-Empfehlung.

### Wenn es nicht klappt

- **Du kannst nichts speichern oder die Einstellungen sind leer:** Der erste Sync legt deine Einstellungen mit Standardwerten an. Ist er noch nicht gelaufen, hole Abschnitt 12 nach.
- **Zahlen ändern sich nach dem Speichern nicht:** Das ist normal, bis `rescore` (oder der nächste Sync für neue Tage) gelaufen ist.
- **Das Ablaufdatum wird nicht übernommen:** Datum im Format Tag, Monat, Jahr, wie es das Feld verlangt, noch einmal speichern.

**Erledigt, wenn:**

- [ ] Alle Einstellungen sind ausgefüllt, auch das Ablaufdatum des Garmin-Keys.
- [ ] `rescore` ist einmal grün gelaufen.

---

## 14. Handy-Installation

Puls ist eine **PWA** (eine Webseite, die sich wie eine App installieren lässt). Sie bekommt ein Symbol auf dem Startbildschirm und öffnet sich ohne Browserleiste.

**iPhone (Safari):**

1. Öffne deine Adresse in **Safari** (nicht in einem anderen Browser).
2. Tippe auf **Teilen** (Quadrat mit Pfeil nach oben).
3. Scrolle in der Liste und tippe auf **"Zum Home-Bildschirm"** (steht er nicht gleich sichtbar da, tippe zuerst auf **Mehr**).
4. Tippe auf **Hinzufügen**.

**Android (Chrome):**

1. Öffne deine Adresse in **Chrome**.
2. Tippe oben rechts auf das **Menü** (drei Punkte).
3. Tippe auf **"App installieren"** (je nach Version heißt es **"Zum Startbildschirm hinzufügen"**).
4. Bestätige.

### Das solltest du jetzt sehen

- Auf dem Startbildschirm liegt ein neues Symbol **Puls**. Beim Öffnen erscheint die App im Vollbild, dunkel, ohne Browser-Adressleiste.

### Wenn es nicht klappt

- **Der Eintrag fehlt in der Liste:** iPhone: Du bist nicht in Safari. Android: Öffne die Seite im Chrome-Browser und warte kurz, bis sie komplett geladen ist.
- **Du musst dich in der installierten App noch einmal anmelden:** Das kommt vor, vor allem auf dem iPhone. Die installierte App hat einen eigenen Speicher. Melde dich einmal an, danach bleibst du angemeldet.
- **Die App zeigt noch den alten Stand nach einem Update:** Schließe sie ganz und öffne sie neu. Gesundheitsdaten werden nie aus einem Zwischenspeicher gezeigt, nur das Seitengerüst.

**Erledigt, wenn:**

- [ ] Puls liegt als Symbol auf dem Startbildschirm.
- [ ] Du bist in der installierten App angemeldet und siehst deine Daten.

---

## 15. Fehlersuche

Eine längere Liste mit allen Symptomen steht in [TROUBLESHOOTING.md](TROUBLESHOOTING.md). Hier die wichtigsten.

| Symptom | Ursache | Lösung |
|---|---|---|
| Anmeldung klappt nicht ("E-Mail oder Passwort falsch.") | Tippfehler, falscher Benutzer oder Benutzer nicht bestätigt | In Supabase unter **Authentication → Users** prüfen, ob der Benutzer existiert und bestätigt ist. In der Benutzerverwaltung ein neues Passwort setzen (je nach Oberfläche am Eintrag des Benutzers). Notfalls Benutzer löschen und neu anlegen: Dann neue UID in `OWNER_USER_ID` eintragen und `sync` starten. Achtung: Mit dem Benutzer werden auch deine Journal-Antworten, Ereignisse und Einstellungen gelöscht |
| Leere Seite oder 404 | **Pages**-Quelle nicht auf **GitHub Actions**, **Deploy** nie grün gelaufen oder falsche Adresse (der Pfad ist der Repo-Name) | Abschnitt 10 wiederholen: **Settings → Pages → Source: GitHub Actions**, dann **Actions → Deploy → Run workflow**. Adresse prüfen: `https://DEIN-NUTZERNAME.github.io/puls/` |
| "Konfiguration fehlt" auf der Anmeldeseite | Variablen `VITE_SUPABASE_URL` oder `VITE_SUPABASE_ANON_KEY` fehlen oder waren beim Deploy noch nicht gesetzt | Abschnitt 9 prüfen, danach **Deploy** neu starten |
| "Garmin-Key ungültig oder abgelaufen" (rotes Banner, Lauf-Status `auth_error`) | Schlüssel abgelaufen oder falsch kopiert | Neuen Schlüssel erzeugen, Secret `GARMIN_PERSONAL_API_KEY` ersetzen, Ablaufdatum in der App aktualisieren, `check` starten (Abschnitt 16) |
| Gelbes Banner "Letzter Sync vor ... Std." (älter als 24 Stunden) | Geplanter Workflow wurde von GitHub deaktiviert (nach 60 Tagen ohne Aktivität im Repo), oder Läufe sind rot | **Actions → Sync**: Steht dort ein Hinweis, dass der Workflow deaktiviert ist, klicke auf **Enable workflow**. Danach **Run workflow** mit `sync` |
| "Daten konnten nicht geladen werden", Hinweis auf pausiertes Projekt | Supabase Free pausiert Projekte nach etwa 7 Tagen ohne Aktivität | Supabase-Dashboard öffnen, Projekt auswählen und auf **Restore project** bzw. **Resume project** klicken. Danach `sync` von Hand starten |
| Werte fehlen oder sehen komisch aus | Die Feldnamen in Garmins Antworten weichen von den Annahmen von Puls ab | Modus **`probe`** mit Datum starten (siehe unten) und die Datei an Claude schicken |
| Lauf-Status `rate_limited` | Garmin hat gebremst (Fehler 429) | Warten. Nichts tun, nicht von Hand wiederholen. Der nächste geplante Lauf macht weiter |

### So nutzt du den Probe-Modus

1. **Actions → Sync → Run workflow**, bei **mode** den Eintrag **`probe`** wählen, bei **probe_date** ein Datum im Format `JJJJ-MM-TT` eintragen, an dem Daten fehlen oder komisch sind (zum Beispiel `2026-11-28`), dann **Run workflow**.
2. Warte, bis der Lauf grün ist. Die Datei wird in die Datenbank geschrieben, **nicht** ins öffentliche Log.
3. Öffne die App: **Mehr → Einstellungen** und klicke auf **Probe-Datei herunterladen**. Du bekommst eine Datei `puls-probe-JJJJ-MM-TT.json`.
4. Schicke diese Datei **an Claude**. Sie enthält rohe Garmin-Antworten für diesen einen Tag (E-Mail-Adressen, Namen und GPS-Angaben sind schon geschwärzt, deine Gesundheitswerte vom Tag aber nicht). Poste sie deshalb nirgends öffentlich.
5. Claude passt den Parser an. Danach startest du **Sync** mit dem Modus **`reparse`**, das berechnet alles aus den schon gespeicherten Rohdaten neu, ohne Garmin zu fragen.

---

## 16. Wartung

**Einmal im Jahr: Garmin-Key erneuern.** Er läuft spätestens nach einem Jahr ab. So gehst du vor:

1. Erzeuge in Garmin Connect einen neuen Schlüssel (Abschnitt 7).
2. GitHub: **Settings → Secrets and variables → Actions → Secrets**, beim Secret `GARMIN_PERSONAL_API_KEY` auf das **Stift-Symbol** klicken, den neuen Schlüssel einfügen und speichern.
3. In der App unter **Einstellungen** das **Ablaufdatum Garmin-Key** auf das neue Datum setzen.
4. **Actions → Sync → Run workflow → `check`** starten. Alle Häkchen müssen grün sein.

**Woran erinnert dich Puls?** Garmin schickt etwa 1 Woche vorher eine E-Mail. Puls zeigt **14 Tage vor Ablauf** ein gelbes Banner "Garmin-Key läuft in x Tagen ab" und nach dem Ablauf ein rotes. Das funktioniert nur, wenn du das Ablaufdatum eingetragen hast.

**Was sind die "Keepalive"-Commits?** GitHub schaltet geplante Workflows in öffentlichen Repos nach 60 Tagen ohne Aktivität im Repo ab. Damit das nicht passiert, legt der Sync-Workflow selbst einen **leeren Eintrag** mit dem Text "chore: keepalive (verhindert Deaktivierung geplanter Workflows)" an, sobald der letzte Eintrag älter als 45 Tage ist. Du siehst ihn in der Commit-Liste. Das ist Absicht und ändert keinen Code. Die Webseite wird dadurch nicht neu gebaut.

**Supabase-Pause:** Supabase Free pausiert ein Projekt nach etwa 7 Tagen ohne Aktivität. Der Sync (6-mal am Tag) hält es wach. Fällt der Sync aber länger aus, kann es trotzdem pausiert werden: Dashboard öffnen, Projekt auswählen, **Restore project** bzw. **Resume project** klicken, danach `sync` von Hand starten.

**Kurzer Gesundheitscheck (zum Beispiel einmal im Monat):**

- [ ] Banner in der App? Wenn nicht, ist alles gut.
- [ ] Unter **Einstellungen → Sync-Status** ist der letzte erfolgreiche Sync jünger als 24 Stunden.
- [ ] GitHub-Mails "Run failed" ernst nehmen: In **Actions** nachsehen, was rot ist.

**Wenn sich GitHub oder Supabase ändern:** Menünamen können sich verschieben. Suche immer den Eintrag, der dasselbe tut, und frage im Zweifel Claude.
