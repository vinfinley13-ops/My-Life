# SPEC.md – WHOOP-Nachbau für Garmin Fenix 8 ("Puls")

Status: verbindlich, Version 1.0, Stand 29.11.2026. Grundlage: die Anforderungen und Interview-Entscheidungen des Auftraggebers sowie Quellcode des offiziellen Garmin-Clients (`garmin-connect-personal-api-python` 1.1.0).

Kennzeichnung in diesem Dokument:
- **[BELEGT]**: im Garmin-Client-Code, seinen Tests oder in der Recherche zum Auftrag als verifiziert nachweisbar.
- **[ANNAHME]**: nicht verifiziert; die Implementierung muss defensiv damit umgehen.
- **[FEST]**: Festlegung dieser Spezifikation (Designentscheidung, nicht verhandelbar ohne Spec-Änderung).

Arbeitstitel der App in der UI: **"Puls"** (eigener Name, keine WHOOP-Marke in Logo oder Titel).

---

## 1. Ziel und Umfang

Eine private, installierbare Web-App (PWA) für genau einen Nutzer, die Daten seiner Garmin Fenix 8 mehrmals täglich automatisch abholt, daraus WHOOP-ähnliche Kennzahlen (Recovery, Strain, Schlafleistung) selbst berechnet und sie im dunklen WHOOP-Look auf Deutsch anzeigt, Handy zuerst. Garmins eigene Werte (Body Battery, Garmin-Schlafscore) erscheinen klein daneben als Gegencheck.

Enthalten: Home mit drei Ringen, Detailseiten Recovery/Strain/Schlaf, Trends mit Ereignis-Markern, Aktivitäten, Coaching (Strain-Ziel, Schlafplaner), Journal mit Impacts, Stress-Monitor (0–3) und Health-Monitor, Wochen- und Monatsberichte mit Heatmaps, Healthspan-Light, Ereignis-Verwaltung, Einstellungen, Demo-Modus, PWA.

**Ausdrücklich nicht gebaut:** EKG, Blutdruck-Insights, Bluttests, soziale Funktionen (Community, Teams, Freunde), Women's Health/Zyklus (die Garmin-Endpunkte `menstrual-cycle-*` werden nicht aufgerufen), Kraft-Logbuch, CSV-Export, Mehrbenutzerbetrieb, Registrierung, eigener Server, Vercel, Push-Benachrichtigungen, Training Readiness/Training Load (nicht vorausgesetzt, da im Personal API unklar), Ernährung, Gewicht, Hydration.

---

## 2. Architektur

### 2.1 Datenfluss [FEST]

```
Garmin Personal API ──(Bearer, nur lesend)──▶ GitHub Actions: sync.yml (Python 3.12)
                                                 │  parse → merge → score
                                                 ▼  requests → PostgREST (Service-Role)
                                           Supabase (Postgres + Auth + RLS)
                                                 ▲  supabase-js (Anon-Key + Login-JWT)
                                                 │
                         GitHub Pages: statisches Frontend (Vite/React/TS, PWA)
```

Genau zwei Konten: GitHub (öffentliches Repo, Pages, Actions) und Supabase (Free). Kein weiterer Dienst.

### 2.2 Repo-Layout [FEST]

```
/
├─ web/                         Frontend
│  ├─ index.html
│  ├─ vite.config.ts            base aus VITE_BASE, vite-plugin-pwa
│  ├─ public/icons/             icon.svg, icon-192.png, icon-512.png, icon-maskable-512.png, apple-touch-icon-180.png
│  └─ src/
│     ├─ main.tsx, App.tsx, routes.tsx
│     ├─ types/db.ts            Vertrag (Abschnitt 3.3), 1:1 zum SQL
│     ├─ data/                  DataSource-Interface, SupabaseSource, DemoSource, demoGenerator.ts
│     ├─ lib/                   format.ts (de-DE), zones.ts, sleepPlanner.ts, dates.ts
│     ├─ components/            Ring, Card, StatTile, charts/*, EventMarkers, Banner, EmptyState
│     ├─ screens/               je Bildschirm eine Datei (Abschnitt 6)
│     └─ styles/tokens.css      Design-Tokens
├─ sync/                        Python-Sync (Paket, Aufruf `python -m sync.main`)
│  ├─ __init__.py
│  ├─ requirements.txt          garmin-connect-personal-api-python==1.1.0, requests>=2.31,<3, pytest (dev)
│  ├─ config.py                 Umgebungsvariablen, Sync-Konstanten
│  ├─ garmin.py                 Abruf, Budget, Fehlerklassifikation
│  ├─ parse.py                  defensiver Parser (Kandidaten-Felder)
│  ├─ scoring.py                reine Funktionen + ScoringConfig
│  ├─ supa.py                   minimaler PostgREST-Client mit requests
│  ├─ models.py                 Spaltenlisten je Tabelle (Vertrag)
│  ├─ pipeline.py               Ablauf eines Laufs
│  ├─ main.py                   CLI: --mode sync|backfill|rescore|reparse|probe|check
│  ├─ probe.py, check.py
│  └─ tests/                    pytest + fixtures/
├─ supabase/
│  └─ schema.sql                vollständiges SQL (Abschnitt 3.2), idempotent ausführbar
├─ .github/workflows/
│  ├─ sync.yml
│  └─ deploy.yml
└─ docs/
   ├─ SETUP.md                  deutsche Schritt-für-Schritt-Anleitung
   ├─ SCORING.md                verständliche Erklärung der Formeln (aus Abschnitt 5 abgeleitet)
   └─ TROUBLESHOOTING.md
```

### 2.3 Frontend-Festlegungen [FEST]

- Vite 5+, React 18+, TypeScript strict, `react-router-dom` mit **HashRouter** (GitHub Pages kennt keine SPA-Fallbacks; Routen als `#/…`).
- Erlaubte Laufzeit-Abhängigkeiten: `react`, `react-dom`, `react-router-dom`, `@supabase/supabase-js`. Build: `vite`, `@vitejs/plugin-react`, `typescript`, `vite-plugin-pwa`. **Keine** Chart-, UI-, Datums- oder State-Bibliothek. Diagramme sind eigene SVG-Komponenten.
- Datenzugriff ausschließlich über das Interface `DataSource` (`web/src/data/DataSource.ts`), zwei Implementierungen: `SupabaseSource` und `DemoSource`. Bildschirme kennen nur `DataSource`.
- PWA: `vite-plugin-pwa` mit `generateSW`, `registerType: 'autoUpdate'`; App-Shell precache; Anfragen an `*.supabase.co` `NetworkOnly` (keine veralteten Gesundheitsdaten aus dem Cache). Manifest: `name: "Puls"`, `short_name: "Puls"`, `display: "standalone"`, `background_color` und `theme_color` = `#0B0B0D`, `start_url: "./"`, `scope: "./"`, Icons 192/512/maskable 512; `apple-touch-icon` 180 in `index.html`.
- Demo-Modus: aktiv, wenn `?demo` in `location.search` steht **oder** `demo` im Query-Teil des Hashs (`#/?demo`) **oder** der Schalter "Demo ansehen" auf der Login-Seite gedrückt wurde (setzt `sessionStorage.demo = "1"`). Im Demo-Modus wird `@supabase/supabase-js` nicht initialisiert und kein Netzwerkzugriff ausgeführt. Banner oben: "Demo-Modus – Beispieldaten, keine echten Werte". Daten deterministisch (Abschnitt 6.6).

### 2.4 Sync-Festlegungen [FEST]

- Python 3.12, offizieller Garmin-Client (`PersonalApiAuthenticator`, `GarminPersonalApiClient`), Supabase ausschließlich über `requests` gegen `${SUPABASE_URL}/rest/v1/…` (PostgREST) und `${SUPABASE_URL}/auth/v1/admin/users/{id}` (nur `check.py`). Kein `supabase-py`.
- Header an Supabase: immer `apikey: <SERVICE_ROLE_KEY>`; zusätzlich `Authorization: Bearer <SERVICE_ROLE_KEY>` nur, wenn der Key mit `eyJ` beginnt (Legacy-JWT-Key). [ANNAHME: Neue Supabase-Secret-Keys (`sb_secret_…`) werden nur im `apikey`-Header akzeptiert; `check.py` prüft das real.]
- Token-Cache des Garmin-Clients wird auf `${RUNNER_TEMP:-/tmp}/garmin-bearer-token.json` gesetzt (Parameter `bearer_token_cache_file`), nie ins Repo.

### 2.5 Single-User und Sicherheit [FEST]

- Jede Tabelle hat `user_id uuid` (Referenz `auth.users`). RLS ist an allen Tabellen aktiv. Der angemeldete Besitzer liest seine Zeilen; schreiben darf er nur Nutzereingaben (`settings`, `journal_questions`, `journal_entries`, `events`). Alles Berechnete schreibt nur der Sync mit Service-Role-Key (umgeht RLS).
- Sign-ups in Supabase deaktiviert (Auth → Providers → Email → "Allow new users to sign up" aus). Der eine Nutzer wird im Dashboard angelegt.
- Das Repo ist öffentlich (Pages Free). Öffentlich sind Code, Anon-Key, Supabase-URL **und die Actions-Logs**. Daraus folgt: **Logs enthalten keine Gesundheitswerte, keine Keys, keine Tokens, keine E-Mail-Adressen**, nur Zählungen, Endpunktnamen, Statuscodes und fehlende Feldnamen. Keine Workflow-Artefakte mit Daten (Artefakte öffentlicher Repos sind für Fremde abrufbar).

---

## 3. Datenmodell

### 3.1 Konventionen

- `date` = lokales Kalenderdatum (Zeitzone `settings.timezone`, Default `Europe/Berlin`), entspricht Garmins `calendarDate` [ANNAHME: Garmin liefert lokale Kalenderdaten].
- Schlaf gehört zum Datum des **Aufwachmorgens**. Die Zeile `daily_metrics(date = D)` enthält: die Nacht, die am Morgen D endet, die Recovery von D, den Strain des Tages D und den Schlafbedarf für die Nacht D→D+1 (`sleep_need_tonight_min`).
- Zeiten als `timestamptz` (UTC gespeichert), Dauern in Minuten (`smallint`) bzw. Sekunden (`int`) wie im Spaltennamen angegeben.
- Alle von Garmin stammenden Spalten sind nullable. Berechnete Spalten sind null, wenn die Mindestdaten fehlen; der Grund steht in `data_flags`.

### 3.2 SQL (`supabase/schema.sql`)

```sql
-- Idempotent ausführbar im Supabase SQL Editor.
create extension if not exists pgcrypto;

-- ---------- settings (Nutzereingaben) ----------
create table if not exists public.settings (
  user_id              uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  age                  smallint check (age between 10 and 100),
  sex                  text not null default 'male' check (sex in ('male','female')),
  max_hr               smallint check (max_hr between 120 and 230),
  base_sleep_need_min  smallint not null default 480 check (base_sleep_need_min between 360 and 600),
  wake_time_weekday    time not null default '06:30',
  wake_time_weekend    time not null default '08:30',
  sleep_goal_pct       smallint not null default 100 check (sleep_goal_pct in (70,85,100)),
  garmin_key_expires_on date,
  baseline_window_days smallint not null default 14 check (baseline_window_days in (14,30)),
  timezone             text not null default 'Europe/Berlin',
  updated_at           timestamptz not null default now()
);

-- ---------- daily_metrics (ein Datensatz pro Tag; nur Sync schreibt) ----------
create table if not exists public.daily_metrics (
  user_id               uuid not null references auth.users(id) on delete cascade,
  date                  date not null,
  -- Garmin-Rohgrößen
  resting_hr            smallint,         -- bpm
  hrv_ms                real,             -- nächtlicher HRV-Mittelwert (Garmin "last night avg")
  hrv_weekly_avg_ms     real,
  hrv_status            text,             -- Garmin-Status als Text, nur Anzeige
  respiration_rate      real,             -- Atemzüge/min, Schlafmittel
  spo2_avg              real,             -- %
  spo2_min              real,             -- %
  steps                 integer,
  distance_m            integer,
  active_kcal           integer,
  body_battery_min      smallint,
  body_battery_max      smallint,
  body_battery_charged  smallint,
  body_battery_drained  smallint,
  garmin_sleep_score    smallint,         -- 0..100
  garmin_stress_avg     smallint,         -- Garmin-Skala 0..100
  garmin_stress_max     smallint,
  vo2max                real,
  garmin_fitness_age    real,
  sleep_start           timestamptz,      -- Einschlaf-/Bettzeit
  sleep_end             timestamptz,      -- Aufwachzeit
  sleep_asleep_min      smallint,         -- leicht + tief + REM
  sleep_light_min       smallint,
  sleep_deep_min        smallint,
  sleep_rem_min         smallint,
  sleep_awake_min       smallint,
  sleep_in_bed_min      smallint,         -- sleep_end - sleep_start
  nap_min               smallint,         -- Nickerchen an Tag D
  -- abgeleitete Werte (scoring.py)
  sleep_need_min        smallint,         -- Bedarf der Nacht, die am Morgen D endete
  sleep_debt_min        smallint,
  sleep_performance     smallint,         -- 0..100
  sleep_efficiency      smallint,         -- 0..100
  sleep_consistency     smallint,         -- 0..100
  restorative_pct       smallint,         -- (tief+REM)/asleep*100
  recovery              smallint check (recovery between 1 and 99),
  recovery_zone         text check (recovery_zone in ('red','yellow','green')),
  trimp                 real,
  strain                real check (strain between 0 and 21),
  strain_source         text check (strain_source in ('hr_series','activities_fallback')),
  zone_seconds          integer[],        -- Länge 6: Zone 0..5 (Abschnitt 5.3)
  stress_score          real check (stress_score between 0 and 3),
  stress_high_min       smallint,         -- Minuten mit Stress >= 2
  health_status         text check (health_status in ('ok','warn','alert','insufficient')),
  health_flags          jsonb,            -- Abschnitt 5.7
  strain_target_low     real,
  strain_target_high    real,
  sleep_need_tonight_min smallint,
  recommended_bedtime   time,             -- lokale Uhrzeit für sleep_goal_pct
  healthspan_score      real,             -- 0..1
  healthspan_age        real,
  baseline              jsonb,            -- verwendete Mittel/SD, Anzahl Tage
  data_flags            text[] not null default '{}',
  scoring_version       text,
  raw_updated_at        timestamptz,
  scored_at             timestamptz,
  primary key (user_id, date)
);

-- ---------- intraday_series (kompakte Tagesverläufe; nur Sync) ----------
create table if not exists public.intraday_series (
  user_id   uuid not null references auth.users(id) on delete cascade,
  date      date not null,
  metric    text not null check (metric in ('hr','stress','body_battery')),
  start_at  timestamptz not null,       -- lokale Mitternacht von date
  step_sec  smallint not null,          -- hr: 120, stress: 180, body_battery: 180
  "values"  smallint[] not null,        -- feste Rasterlänge (86400/step_sec), null = keine Messung
  primary key (user_id, date, metric)
);

-- ---------- activities (nur Sync) ----------
create table if not exists public.activities (
  user_id            uuid not null references auth.users(id) on delete cascade,
  garmin_activity_id bigint not null,
  date               date not null,
  start_at           timestamptz not null,
  name               text,
  type_key           text,             -- z. B. running, strength_training
  duration_s         integer,
  avg_hr             smallint,
  max_hr             smallint,
  kcal               integer,
  distance_m         real,
  zone_seconds       integer[],        -- Länge 6, eigene HRR-Zonen
  zone_source        text check (zone_source in ('hr_series','garmin_zones','none')),
  trimp              real,
  strain_activity    real,             -- Strain dieser Einheit allein (0..21)
  strain_share_pct   real,             -- Anteil am Tages-TRIMP in %
  raw_updated_at     timestamptz not null default now(),
  primary key (user_id, garmin_activity_id)
);
create index if not exists activities_user_start on public.activities (user_id, start_at desc);

-- ---------- Journal ----------
create table if not exists public.journal_questions (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null default auth.uid() references auth.users(id) on delete cascade,
  key        text not null,
  text       text not null,
  active     boolean not null default true,
  sort       smallint not null default 0,
  created_at timestamptz not null default now(),
  unique (user_id, key)
);

create table if not exists public.journal_entries (
  user_id     uuid not null default auth.uid() references auth.users(id) on delete cascade,
  date        date not null,              -- Tag des Verhaltens; wirkt auf Recovery von date+1
  question_id uuid not null references public.journal_questions(id) on delete cascade,
  answer      boolean not null,
  updated_at  timestamptz not null default now(),
  primary key (user_id, date, question_id)
);

create table if not exists public.journal_impacts (   -- nur Sync
  user_id     uuid not null references auth.users(id) on delete cascade,
  question_id uuid not null references public.journal_questions(id) on delete cascade,
  n_yes       smallint not null,
  n_no        smallint not null,
  mean_yes    real,
  mean_no     real,
  diff        real,
  category    text not null check (category in ('insufficient','none','slight_pos','slight_neg','strong_pos','strong_neg')),
  window_days smallint not null,
  computed_at timestamptz not null default now(),
  primary key (user_id, question_id)
);

-- ---------- events (Ereignis-Marker) ----------
create table if not exists public.events (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null default auth.uid() references auth.users(id) on delete cascade,
  start_date date not null,
  end_date   date,                         -- null = eintägig
  type       text not null check (type in ('exam','competition','travel','illness','other')),
  label      text not null check (char_length(label) between 1 and 60),
  note       text,
  created_at timestamptz not null default now(),
  check (end_date is null or end_date >= start_date)
);
create index if not exists events_user_start on public.events (user_id, start_date);

-- ---------- Sync-Betrieb ----------
create table if not exists public.sync_runs (
  id               bigint generated always as identity primary key,
  user_id          uuid not null references auth.users(id) on delete cascade,
  started_at       timestamptz not null default now(),
  finished_at      timestamptz,
  mode             text not null,
  status           text not null check (status in ('running','success','partial','auth_error','rate_limited','failed')),
  days_fetched     integer not null default 0,
  days_scored      integer not null default 0,
  garmin_requests  integer not null default 0,
  endpoints_failed jsonb not null default '{}',   -- {"sleep": "HTTP 500", ...}
  parse_warnings   jsonb not null default '[]',   -- [{"endpoint","field","count"}]
  error_text       text                           -- bereinigt, max. 2000 Zeichen
);
create index if not exists sync_runs_user_started on public.sync_runs (user_id, started_at desc);

create table if not exists public.sync_state (
  user_id               uuid primary key references auth.users(id) on delete cascade,
  backfill_complete     boolean not null default false,
  backfill_oldest_date  date,          -- ältestes bisher abgefragtes Datum (Range-Endpunkte)
  detail_cursor_date    date,          -- Tages-Endpunkte sind ab hier bis heute geladen
  disabled_endpoints    jsonb not null default '{}',
  last_success_at       timestamptz
);

create table if not exists public.raw_payloads (    -- nur Sync, kein Frontend-Zugriff
  user_id    uuid not null references auth.users(id) on delete cascade,
  endpoint   text not null,
  date       date not null,               -- bei Range-Abfragen: Startdatum des Blocks
  fetched_at timestamptz not null default now(),
  payload    jsonb,
  primary key (user_id, endpoint, date)
);

create table if not exists public.probe_dumps (
  id         bigint generated always as identity primary key,
  user_id    uuid not null references auth.users(id) on delete cascade,
  for_date   date not null,
  created_at timestamptz not null default now(),
  payload    jsonb not null
);

-- ---------- RLS ----------
alter table public.settings          enable row level security;
alter table public.daily_metrics     enable row level security;
alter table public.intraday_series   enable row level security;
alter table public.activities        enable row level security;
alter table public.journal_questions enable row level security;
alter table public.journal_entries   enable row level security;
alter table public.journal_impacts   enable row level security;
alter table public.events            enable row level security;
alter table public.sync_runs         enable row level security;
alter table public.sync_state        enable row level security;
alter table public.raw_payloads      enable row level security;
alter table public.probe_dumps       enable row level security;

-- Nur lesen (Ergebnisse des Syncs)
do $$ declare t text; begin
  foreach t in array array['daily_metrics','intraday_series','activities','journal_impacts',
                           'sync_runs','sync_state','probe_dumps'] loop
    execute format('drop policy if exists owner_select on public.%I', t);
    execute format('create policy owner_select on public.%I for select to authenticated
                    using (user_id = (select auth.uid()))', t);
  end loop;
end $$;

-- Lesen und schreiben (Nutzereingaben)
do $$ declare t text; begin
  foreach t in array array['settings','journal_questions','journal_entries','events'] loop
    execute format('drop policy if exists owner_all on public.%I', t);
    execute format('create policy owner_all on public.%I for all to authenticated
                    using (user_id = (select auth.uid()))
                    with check (user_id = (select auth.uid()))', t);
  end loop;
end $$;
-- raw_payloads: absichtlich keine Policy (nur Service-Role).

revoke all on all tables in schema public from anon;
grant select on public.daily_metrics, public.intraday_series, public.activities, public.journal_impacts,
                public.sync_runs, public.sync_state, public.probe_dumps to authenticated;
grant select, insert, update, delete on public.settings, public.journal_questions,
                public.journal_entries, public.events to authenticated;

create or replace function public.touch_updated_at() returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end $$;
drop trigger if exists settings_touch on public.settings;
create trigger settings_touch before update on public.settings for each row execute function public.touch_updated_at();
drop trigger if exists journal_entries_touch on public.journal_entries;
create trigger journal_entries_touch before update on public.journal_entries for each row execute function public.touch_updated_at();
```

Idempotente Upserts (PostgREST `?on_conflict=`): `daily_metrics(user_id,date)`, `intraday_series(user_id,date,metric)`, `activities(user_id,garmin_activity_id)`, `journal_impacts(user_id,question_id)`, `raw_payloads(user_id,endpoint,date)`, `sync_state(user_id)`, `settings(user_id)` (nur Anlegen, `resolution=ignore-duplicates`), `journal_questions(user_id,key)` (`ignore-duplicates`).

**Ersteinrichtung durch den Sync** (`ensure_owner_rows`, jeder Lauf): legt `settings` und `sync_state` an, falls fehlend, und die Standardfragen (`ignore-duplicates`):

| key | text |
|---|---|
| alcohol | Alkohol getrunken? |
| late_caffeine | Koffein nach 14 Uhr? |
| screen_in_bed | Handy im Bett genutzt? |
| late_meal | Weniger als 2 Stunden vor dem Schlafen gegessen? |
| strength | Krafttraining gemacht? |
| felt_stressed | Gestresst gefühlt? |
| sick | Krank oder angeschlagen? |
| late_bed | Nach 23 Uhr ins Bett? |

Aufbewahrung: `raw_payloads` für `heart_rate`, `daily_stress`, `body_battery` älter als 120 Tage löscht der Sync (`DELETE … ?endpoint=in.(…)&date=lt.…`); übrige Rohdaten bleiben (ermöglichen `reparse` ohne Garmin-Abruf). `probe_dumps`: maximal 5 neueste behalten.

### 3.3 TypeScript-Vertrag (`web/src/types/db.ts`)

PostgREST-Abbildung: `date` → `"YYYY-MM-DD"`, `timestamptz` → ISO-String, `time` → `"HH:MM:SS"`, `real`/`smallint`/`integer`/`bigint` → `number`, Arrays → Arrays, `jsonb` → Objekt.

```ts
export type ISODate = string; export type ISODateTime = string; export type TimeOfDay = string;
export type RecoveryZone = 'red' | 'yellow' | 'green';
export type HealthStatus = 'ok' | 'warn' | 'alert' | 'insufficient';
export type DataFlag =
  | 'baseline_insufficient' | 'baseline_provisional' | 'no_hrv' | 'no_rhr' | 'no_sleep'
  | 'awaiting_sleep' | 'no_hr_series' | 'hr_series_sparse' | 'no_stress_series'
  | 'sleep_stages_missing' | 'max_hr_estimated';

export interface SettingsRow {
  user_id: string; age: number | null; sex: 'male' | 'female'; max_hr: number | null;
  base_sleep_need_min: number; wake_time_weekday: TimeOfDay; wake_time_weekend: TimeOfDay;
  sleep_goal_pct: 70 | 85 | 100; garmin_key_expires_on: ISODate | null;
  baseline_window_days: 14 | 30; timezone: string; updated_at: ISODateTime;
}

export interface HealthFlag {
  metric: 'hrv' | 'resting_hr' | 'respiration' | 'spo2';
  value: number | null; low: number | null; high: number | null;   // Normalbereich
  status: 'ok' | 'warn' | 'alert' | 'insufficient'; z: number | null;
}
export interface Baseline {
  days: number; hrv_ln_mean: number | null; hrv_ln_sd: number | null;
  rhr_mean: number | null; rhr_sd: number | null; resp_mean: number | null; resp_sd: number | null;
  stress_mean: number | null; stress_sd: number | null;
}

export interface DailyMetricsRow {
  user_id: string; date: ISODate;
  resting_hr: number | null; hrv_ms: number | null; hrv_weekly_avg_ms: number | null; hrv_status: string | null;
  respiration_rate: number | null; spo2_avg: number | null; spo2_min: number | null;
  steps: number | null; distance_m: number | null; active_kcal: number | null;
  body_battery_min: number | null; body_battery_max: number | null;
  body_battery_charged: number | null; body_battery_drained: number | null;
  garmin_sleep_score: number | null; garmin_stress_avg: number | null; garmin_stress_max: number | null;
  vo2max: number | null; garmin_fitness_age: number | null;
  sleep_start: ISODateTime | null; sleep_end: ISODateTime | null;
  sleep_asleep_min: number | null; sleep_light_min: number | null; sleep_deep_min: number | null;
  sleep_rem_min: number | null; sleep_awake_min: number | null; sleep_in_bed_min: number | null; nap_min: number | null;
  sleep_need_min: number | null; sleep_debt_min: number | null; sleep_performance: number | null;
  sleep_efficiency: number | null; sleep_consistency: number | null; restorative_pct: number | null;
  recovery: number | null; recovery_zone: RecoveryZone | null;
  trimp: number | null; strain: number | null; strain_source: 'hr_series' | 'activities_fallback' | null;
  zone_seconds: number[] | null; stress_score: number | null; stress_high_min: number | null;
  health_status: HealthStatus | null; health_flags: HealthFlag[] | null;
  strain_target_low: number | null; strain_target_high: number | null;
  sleep_need_tonight_min: number | null; recommended_bedtime: TimeOfDay | null;
  healthspan_score: number | null; healthspan_age: number | null;
  baseline: Baseline | null; data_flags: DataFlag[]; scoring_version: string | null;
  raw_updated_at: ISODateTime | null; scored_at: ISODateTime | null;
}

export interface IntradaySeriesRow {
  user_id: string; date: ISODate; metric: 'hr' | 'stress' | 'body_battery';
  start_at: ISODateTime; step_sec: number; values: (number | null)[];
}
export interface ActivityRow {
  user_id: string; garmin_activity_id: number; date: ISODate; start_at: ISODateTime;
  name: string | null; type_key: string | null; duration_s: number | null;
  avg_hr: number | null; max_hr: number | null; kcal: number | null; distance_m: number | null;
  zone_seconds: number[] | null; zone_source: 'hr_series' | 'garmin_zones' | 'none' | null;
  trimp: number | null; strain_activity: number | null; strain_share_pct: number | null; raw_updated_at: ISODateTime;
}
export interface JournalQuestionRow { id: string; user_id: string; key: string; text: string; active: boolean; sort: number; created_at: ISODateTime; }
export interface JournalEntryRow { user_id: string; date: ISODate; question_id: string; answer: boolean; updated_at: ISODateTime; }
export type ImpactCategory = 'insufficient' | 'none' | 'slight_pos' | 'slight_neg' | 'strong_pos' | 'strong_neg';
export interface JournalImpactRow {
  user_id: string; question_id: string; n_yes: number; n_no: number;
  mean_yes: number | null; mean_no: number | null; diff: number | null;
  category: ImpactCategory; window_days: number; computed_at: ISODateTime;
}
export type EventType = 'exam' | 'competition' | 'travel' | 'illness' | 'other';
export interface EventRow { id: string; user_id: string; start_date: ISODate; end_date: ISODate | null; type: EventType; label: string; note: string | null; created_at: ISODateTime; }
export type SyncStatus = 'running' | 'success' | 'partial' | 'auth_error' | 'rate_limited' | 'failed';
export interface SyncRunRow {
  id: number; user_id: string; started_at: ISODateTime; finished_at: ISODateTime | null; mode: string;
  status: SyncStatus; days_fetched: number; days_scored: number; garmin_requests: number;
  endpoints_failed: Record<string, string>; parse_warnings: { endpoint: string; field: string; count: number }[];
  error_text: string | null;
}
export interface SyncStateRow { user_id: string; backfill_complete: boolean; backfill_oldest_date: ISODate | null; detail_cursor_date: ISODate | null; disabled_endpoints: Record<string, string>; last_success_at: ISODateTime | null; }
export interface ProbeDumpRow { id: number; user_id: string; for_date: ISODate; created_at: ISODateTime; payload: unknown; }
```

`sync/models.py` enthält dieselben Spaltennamen als Tupel (`DAILY_METRICS_COLUMNS` usw.). Test `test_contract.py` liest `supabase/schema.sql` und `web/src/types/db.ts` per Regex und prüft, dass die Spaltenmengen je Tabelle in SQL, Python und TS identisch sind.

---

## 4. Garmin-Sync

### 4.1 Erkenntnisse aus dem offiziellen Client

[BELEGT] aus `client.py`, `auth.py`, `constants.py`, `errors.py`, `interactive.py`, Tests:
- Basis-URL `https://personal.connectapi.garmin.com`, überschreibbar mit `GARMIN_PERSONAL_API_BASE_URL`; Default-Timeout 30 s.
- Token: `PersonalApiAuthenticator().obtain_token(api_key)` POSTet an `/personalapitoken-service/personal-api/personal-api-key/token` mit `Authorization: ApiKey <key>`. Die Antwort ist **Klartext (der JWT selbst), kein JSON**; Ablauf aus dem JWT-Claim `exp`. Cache wird wiederverwendet, wenn noch > 1 h gültig. `force_refresh=True` erzwingt neues Token; `client.update_bearer_token()` tauscht es im Client.
- Fehler: `HttpError` mit `status_code`, `method`, `url`, `response_text`; die Nachricht enthält `response_text`. Der Client wiederholt **nichts** (auch nicht 401). Netzwerk-/JSON-Fehler kommen als `requests`-Exceptions. Leere Antwort → `None`.
- Parameter: Datumsformat `YYYY-MM-DD`; Range-Endpunkte inklusiv; `get_daily_body_battery(..., chunks=int)` optional; `get_daily_vo2_max(..., sport=["RUNNING","CYCLING"])`; `search_activities(start, limit, start_date, end_date, activity_type, activity_sub_type)` mit Query `start`, `limit`, `startDate`, `endDate`, `activityType`, `activitySubType`. `client.get(path, params=…)` für Endpunkte ohne Wrapper.
- `get_daily_summaries`-Docstring: Antwort ist ein **Objekt mit einem `data`-Array**, auch für einen Tag. Test-Double: `{"data": [{"calendarDate": "...", "movement": {"steps": 123}}]}` – Feldnamen `calendarDate`, `movement.steps` stammen aus einem Test-Double von Garmin, nicht aus einer echten Antwort (hohe, aber nicht volle Sicherheit).
- Aktivitätstypen: Liste von Objekten mit `key` und optional `parent` (vom interaktiven Modus validiert).
- Aktivitätsliste: Garmins eigener Code akzeptiert eine Liste **oder** ein Objekt mit `activities`/`activityList`; Felder `activityId` (Pflicht), Datum aus `startTimeLocal` → `startTimeGMT` → `activityDate` → `date`, Titel aus `activityName` → `title` → `name`. Selbst Garmins Client ist hier also defensiv; wir übernehmen exakt diese Kandidaten.
- Es gibt in Tests und Beispielen **keine** weiteren echten Antwortformen (Schlaf, HRV, HF, Stress, Body Battery, SpO2 unbelegt). Volle Endpunktreferenz laut README: Garmins Swagger-Doku (nicht erreichbar, nicht geprüft).

Alle weiteren Feldnamen unten sind **[ANNAHME]**: Kandidaten, abgeleitet aus der Pfadgleichheit mit der (inoffiziell dokumentierten) Garmin-Connect-Web-API. Sie dienen als erste Kandidaten; maßgeblich werden die Probe-Dateien.

### 4.2 Umgebungsvariablen und Konstanten (`sync/config.py`)

Pflicht: `GARMIN_PERSONAL_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `OWNER_USER_ID`. Fehlt eine, bricht der Lauf mit Exit 2 und deutscher Meldung ab (ohne Wert).

```python
@dataclass(frozen=True)
class SyncConfig:
    block_days: int = 31                 # Range-Abfragen pro Aufruf (Drittquelle: max. 31)
    recent_days: int = 3                 # Normallauf: heute + 2 Vortage neu laden
    rescore_lookback_days: int = 45      # Historie für Baselines beim Scoring
    max_backfill_days: int = 1095        # harte Grenze 3 Jahre
    empty_blocks_to_stop: int = 2        # zwei leere 31-Tage-Blöcke in Folge = Ende der Historie
    detail_initial_days: int = 45        # Tages-Endpunkte beim ersten Lauf
    detail_days_per_run: int = 30        # danach je Lauf weiter rückwärts
    request_budget: int = 600            # max. Garmin-Requests pro Lauf
    time_budget_s: int = 20 * 60
    pause_s: float = 0.4                 # Pause zwischen Requests [ANNAHME: Limits unbekannt]
    activities_page: int = 100
```

### 4.3 Ablauf eines Laufs (`pipeline.run(mode)`)

1. `sync_runs` Zeile mit `status='running'` anlegen; `ensure_owner_rows()`; `settings` und `sync_state` laden.
2. Token holen: `obtain_token(key)`. 401/403 → `auth_error` "Garmin-Key ungültig oder abgelaufen. Neuen Key erzeugen und Secret GARMIN_PERSONAL_API_KEY ersetzen." → Ende (Exit 1, damit GitHub eine Fehlermail schickt).
3. Zeitfenster bestimmen (`today` = lokales Datum in `settings.timezone`):
   - `backfill_complete = false` (erster Lauf oder unterbrochener Backfill): Range-Endpunkte in 31-Tage-Blöcken rückwärts ab `backfill_oldest_date - 1` (beim ersten Mal ab `today`). Ein Block gilt als **leer**, wenn keiner der Range-Endpunkte E1, E4, E6 für irgendeinen Tag einen Nicht-Null-Kernwert (Schritte, Ruhepuls, Schlafdauer, HRV) liefert. Stopp nach `empty_blocks_to_stop` leeren Blöcken, bei `max_backfill_days` oder Budgetende; bei Stopp wegen Leere/Grenze `backfill_complete = true`. Fortschritt nach jedem Block in `sync_state.backfill_oldest_date` speichern (Fortsetzung im nächsten Lauf).
   - Tages-Endpunkte (E5, E7, E8, E10, optional E17): zuerst `today - detail_initial_days + 1 … today`; in späteren Läufen zusätzlich `detail_days_per_run` Tage rückwärts ab `detail_cursor_date - 1` bis `backfill_oldest_date`. Ältere Tage ohne Tagesdetails werden aus Range-Daten gescort (Strain dann `activities_fallback`).
   - Normallauf (`backfill_complete = true`): Range- und Tages-Endpunkte für `today - recent_days + 1 … today` (Schlaf und HRV kommen verspätet). Aktivitäten ebenso. E15 einmal pro Lauf, E13/E14 nur für `today`.
4. Je Endpunkt und Tag/Block abrufen (Reihenfolge E1…E17), rohe JSON in `raw_payloads` upserten, parsen (4.5).
5. Für alle betroffenen Daten bestehende `daily_metrics`-Zeilen laden und **mergen**: neuer Nicht-Null-Wert gewinnt, sonst bleibt der alte (ein ausgefallener Endpunkt löscht nie vorhandene Werte).
6. Scoring chronologisch für alle betroffenen Tage (mit Historie `rescore_lookback_days` davor); Aktivitäts-Strain; `journal_impacts` neu; Healthspan für die letzten betroffenen Tage.
7. Upserts (Batches ≤ 500 Zeilen, je Batch identische Schlüsselmenge, fehlende Werte explizit `null`), `sync_state` aktualisieren, Aufräumen (3.2), `sync_runs` abschließen: `success` (alles ok), `partial` (≥ 1 Endpunkt fehlgeschlagen oder Budget erschöpft), `rate_limited`, `failed` (unerwartete Exception; Exit 1).

Modi: `sync` (Standard, inkl. Backfill-Fortsetzung), `backfill` (wie sync, ignoriert Normalfenster), `rescore` (kein Garmin-Abruf, alle Tage neu berechnen, z. B. nach Änderung von Alter/Max-HF), `reparse` (aus `raw_payloads` neu parsen und scoren), `probe`, `check`.

### 4.4 Endpunkt → Zielspalten (Kandidaten in Prüfreihenfolge)

Notation: Punkt = verschachtelter Schlüssel; `|` trennt Kandidaten; erster plausibler Treffer gewinnt. Zuordnung Datensatz → Tag über `calendarDate|date|summaryDate|startDate`.

| ID | Wrapper (Pfad) | Abruf | Zielspalten ← Kandidaten [ANNAHME außer markiert] |
|---|---|---|---|
| E1 | `get_daily_summaries` (`/usersummary-service/v2/dailysummaries`) | Range-Block | Container `data` [BELEGT]; `steps` ← `movement.steps` [BELEGT, Test-Double] `\|totalSteps\|steps`; `resting_hr` ← `heartRate.restingValue\|heartRate.resting\|restingHeartRate`; `active_kcal` ← `calories.active\|activeKilocalories`; `distance_m` ← `movement.distance\|totalDistanceMeters`; `body_battery_min/max` ← `bodyBattery.lowest\|bodyBatteryLowestValue` / `bodyBattery.highest\|bodyBatteryHighestValue`; `garmin_stress_avg` ← `stress.average\|averageStressLevel` |
| E2 | `get_daily_steps` | Range-Block | nur Fallback `steps` ← `totalSteps\|steps\|values.totalSteps`; `distance_m` ← `totalDistance\|values.totalDistance` |
| E3 | `get_daily_stress` | Range-Block | `garmin_stress_avg` ← `values.overallStressLevel\|overallStressLevel\|averageStressLevel`; `garmin_stress_max` ← `values.maxStressLevel\|maxStressLevel` |
| E4 | `get_daily_sleep_summaries` | Range-Block | gleiche Kandidaten wie E5 (Summenwerte); dient Backfill ohne Tagesabrufe |
| E5 | `get_daily_sleep(date)` | je Tag | Objekt-Präfix `dailySleepDTO.` optional. `sleep_asleep_min` ← `sleepTimeSeconds`/60; Phasen ← `deepSleepSeconds`, `lightSleepSeconds`, `remSleepSeconds`, `awakeSleepSeconds`; `nap_min` ← `napTimeSeconds`/60; `sleep_start/end` ← `sleepStartTimestampGMT\|sleepStartTimestamp\|sleepStartTimestampLocal` / `…End…`; `garmin_sleep_score` ← `sleepScores.overall.value\|sleepScore\|overallSleepScore.value`; `respiration_rate` ← `averageRespirationValue\|avgSleepRespiration\|respiration.avg`; `spo2_avg/min` ← `averageSpO2Value\|avgSpo2` / `lowestSpO2Value`; HRV-Fallback ← `avgOvernightHrv`; RHR-Fallback ← `restingHeartRate` |
| E6 | `get_daily_hrv_summaries` | Range-Block | Container `hrvSummaries\|summaries\|data\|Liste`; `hrv_ms` ← `lastNightAvg\|lastNightAverage\|avgOvernightHrv`; `hrv_weekly_avg_ms` ← `weeklyAvg`; `hrv_status` ← `status` |
| E7 | `get_daily_hrv(date)` | je Tag | Fallback: `hrvSummary.lastNightAvg` usw. wie E6 |
| E8 | `get_daily_heart_rate(date)` | je Tag | Reihe ← `heartRateValues\|heartRateValuesArray\|values\|samples` (Paare `[ts, bpm]` oder Objekte `{timestamp\|startGMT, value\|heartRate}`); `resting_hr` ← `restingHeartRate\|restingHR` (bevorzugt vor E1) |
| E9 | `get_daily_body_battery(start,end)` | Range-Block | je Tag: `charged`, `drained`; Reihe ← `bodyBatteryValuesArray\|values` (Paare oder Tupel; Wert = letzter Eintrag im Bereich 0..100); min/max aus der Reihe, falls E1 nichts liefert |
| E10 | `get_daily_spo2(date)` | je Tag | `spo2_avg` ← `averageSpO2\|avgSleepSpO2\|averageSpo2`; `spo2_min` ← `lowestSpO2\|lowestSpo2` (vor E5) |
| E11 | `search_activities(start,limit=100,start_date,end_date)` | Fenster, Seiten bis < 100 | Liste oder `activities\|activityList` [BELEGT]; `garmin_activity_id` ← `activityId` [BELEGT]; `start_at` ← `startTimeGMT\|startTimeLocal\|activityDate\|date` [BELEGT als Kandidaten]; `name` ← `activityName\|title\|name` [BELEGT als Kandidaten]; `type_key` ← `activityType.typeKey\|activityType.key\|activityType`; `duration_s` ← `duration\|elapsedDuration\|movingDuration`; `avg_hr` ← `averageHR\|avgHr`; `max_hr` ← `maxHR\|maxHr`; `kcal` ← `calories`; `distance_m` ← `distance`; Garmin-Zonen ← `hrTimeInZone_1..5` |
| E12 | `get_activity(id)` | nur wenn E11 keine Zonen und keine HF-Reihe | Zonen ← `summaryDTO.hrTimeInZone_1..5\|hrTimeInZone_1..5` |
| E13 | `get_daily_vo2_max(today-30, today)` | je Lauf | `vo2max` ← `generic.vo2MaxPreciseValue\|generic.vo2MaxValue\|vo2MaxValue` (letzter Wert) |
| E14 | `get_fitness_age(today)` | je Lauf | `garmin_fitness_age` ← `fitnessAge\|achievableFitnessAge` |
| E15 | `get_heart_rate_zones()` | je Lauf | Max-HF-Fallback ← `maxHeartRateUsed\|maxHeartRate` in Liste oder Objekt |
| E16 | `get_user_profile_settings()` | nur `check`/`probe` | keine Spalten |
| E17 | `client.get("/wellness-service/wellness/dailyStress/{date}")` | je Tag, **optional** | nicht im offiziellen Client [ANNAHME: existiert evtl.]; Reihe ← `stressValuesArray\|values`. Bei 403/404 an 3 Tagen in Folge → `sync_state.disabled_endpoints.daily_stress` setzen, nicht mehr aufrufen; Stressverlauf dann aus HF (5.6) |

### 4.5 Defensiver Parser (`sync/parse.py`)

```python
def pick(obj, candidates: tuple[str, ...], *, kind: type = float,
         lo: float | None = None, hi: float | None = None, ctx: ParseCtx) -> Any | None:
    """Erster Kandidat (Punkt-Pfad), der existiert, nicht None ist, in kind umwandelbar
    und in [lo, hi] liegt. Kein Treffer → None und ctx.miss(endpoint, candidates[0])."""
```

Regeln:
- Parser werfen **nie**. Unerwartete Typen (Liste statt Objekt, String statt Zahl) → `None` plus Warnung. Zahlen in Strings (`"52"`) werden akzeptiert.
- Plausibilitätsgrenzen (außerhalb → `None`, Warnung `out_of_range`): Ruhepuls 25–120, HRV 5–300 ms, Atemfrequenz 5–40, SpO2 70–100, Schritte 0–150 000, Schlaf 0–1200 min, Body Battery 0–100, Garmin-Stress 0–100 (negative Werte bedeuten [ANNAHME] "nicht messbar" → `None`), HF-Samples 25–240.
- Einheiten: Sekunden-Felder mit Wert > 172 800 werden als Millisekunden interpretiert (÷ 1000, Warnung `unit_guess`). Zeitstempel: Zahl > 10¹¹ = Epoch-ms, sonst Epoch-s; String = ISO 8601; ohne Offset als UTC, bei `…Local`-Feldern als lokale Zeit in `settings.timezone`.
- Phasen fehlen, Gesamtdauer vorhanden → `sleep_asleep_min` setzen, Flag `sleep_stages_missing`. Phasen vorhanden, Gesamt fehlt → Summe leicht+tief+REM.
- Reihen werden auf das feste Raster (HF 120 s, Stress/Body Battery 180 s, Start lokale Mitternacht) gemittelt; Slots ohne Samples = `null`.
- Warnungen werden je Lauf aggregiert (`endpoint`, `field`, `count`) in `sync_runs.parse_warnings` gespeichert und als eine Logzeile je Paar ausgegeben, zusätzlich mit den **Schlüsselnamen** der obersten Ebene der Antwort (nie Werte), z. B. `WARN parse sleep: none of [sleepTimeSeconds,…] found; top-level keys: dailySleepDTO, sleepLevels`.

### 4.6 Fehlerbehandlung

| Fall | Verhalten |
|---|---|
| Token-POST 401/403 | `auth_error`, Abbruch, Exit 1 |
| Daten-GET 401 | einmal `obtain_token(key, force_refresh=True)` + `update_bearer_token`; erneut 401 → `auth_error`, Abbruch |
| 429 | **keine Wiederholung**; sofort alle weiteren Garmin-Aufrufe dieses Laufs stoppen, bisherige Daten verarbeiten und schreiben, `rate_limited`, Exit 0 |
| 5xx, Timeout, `requests.ConnectionError`, JSON-Fehler | Endpunkt für dieses Datum/Block als fehlgeschlagen in `endpoints_failed`, mit nächstem weitermachen; `partial` |
| 404 bei Tages-Endpunkt | als "keine Daten" werten [ANNAHME]; nicht als Fehler |
| 400 | Fehler des Endpunkts, protokolliert mit Pfad ohne Query-Werte |
| Supabase-Fehler | Wiederholung max. 2× mit 2 s/5 s bei 5xx/Netz; danach `failed`, Exit 1 |
| Budget/Zeit erschöpft | sauber abschließen, `partial`, Fortsetzung im nächsten Lauf |

Idempotenz: Wiederholte Läufe für dieselben Daten erzeugen identische Zeilen (Upsert auf Primärschlüssel, deterministisches Scoring, `scored_at`/`raw_updated_at` ausgenommen). Gleichzeitige Läufe verhindert `concurrency` im Workflow.

### 4.7 Logging ohne Geheimnisse

- `logging` auf INFO; Logger `garmin_personal_api` bleibt an (loggt nur Pfade, [BELEGT]). Eigene Logs: Modus, Fenster, Anzahl Tage/Requests, Endpunkt + Status, Feld-Misses.
- `redact(text)`: ersetzt Key, Service-Key, Bearer-Token (alle aktuell bekannten Werte) sowie Muster `eyJ[\w-]+\.[\w-]+\.[\w-]+`, `sb_secret_\w+`, E-Mail-Adressen durch `***`; wird auf jede Fehlermeldung angewendet, bevor sie geloggt oder in `error_text` gespeichert wird. `HttpError.response_text` wird auf 300 Zeichen gekürzt und ebenfalls redigiert.
- Keine Gesundheitswerte im Log (öffentliche Actions-Logs).

### 4.8 `probe.py`

`python -m sync.main --mode probe --date YYYY-MM-DD [--out datei.json] [--no-upload]`
- Ruft E1–E17 für genau diesen Tag auf (Range-Endpunkte mit start=end=Datum, Aktivitäten des Tages, je eine erste Aktivität mit E12), zusätzlich `get_wellness_activity_summaries` und `get_activity_types` (nur Anzahl).
- Ergebnis-JSON: `{ "probe_version": 1, "for_date", "client_version", "endpoints": { "<id>": { "path", "params", "status", "elapsed_ms", "top_level_keys", "response" } } }`. `response` je Endpunkt auf 300 KB gekürzt (Arrays > 200 Elemente auf die ersten 200 gekürzt, Vermerk `"_truncated": n`).
- Datenschutz-Redaktion vor dem Speichern: Schlüssel, die (case-insensitive) `email|userName|displayName|fullName|profileImage|lat|lon|latitude|longitude|polyline|location|gps` enthalten, werden auf `"***"` gesetzt.
- Lokal: schreibt Datei. In Actions: schreibt in `probe_dumps` (nicht als Artefakt, nicht ins Log). Das Frontend bietet in den Einstellungen "Probe-Datei herunterladen" an, die der Nutzer an Claude schicken kann.

### 4.9 `check.py`

`python -m sync.main --mode check` gibt nur Häkchen-Zeilen aus, Exit 0 nur wenn alles grün:
1. Alle vier Umgebungsvariablen vorhanden (ohne Werte auszugeben).
2. Garmin-Token erhalten, Gültigkeit bis (Uhrzeit).
3. `get_user_profile_settings()` antwortet (nur "ok" und Anzahl Schlüssel).
4. `get_daily_summaries(today, today)` antwortet, Container `data` vorhanden.
5. Supabase REST erreichbar (`GET /rest/v1/settings?select=user_id&limit=1`), Tabellen existieren (alle 12, je `limit=0`).
6. `OWNER_USER_ID` existiert (`GET /auth/v1/admin/users/{id}`).
7. Hinweis, falls `settings.garmin_key_expires_on` fehlt oder < 14 Tage entfernt.

---

## 5. Scoring (`sync/scoring.py`)

**Ehrlichkeitshinweis [FEST]:** WHOOP veröffentlicht keine Formeln. Alle Gleichungen und Konstanten hier sind eigene Annahmen. An WHOOPs öffentliche Angaben angelehnt sind nur: Skalen (Recovery 0–100 % mit Farbgrenzen Rot 1–33, Gelb 34–66, Grün 67–99; Strain 0–21 logarithmisch mit Zonen Leicht 0–9, Moderat 10–13, Hoch 14–17, All Out 18–21; Stress 0–3), die Eingangsgrößen (HRV, Ruhepuls, Schlafleistung, Atemfrequenz mit geringem Gewicht), Herzfrequenzreserve mit 14-Tage-Ruhepuls, 14-Tage-Baseline, Bestandteile des Schlafbedarfs, Effizienz-Definition, 4-Tage-Konsistenz, Schlafziele 100/85/70 %, Healthspan-Idee (öffentliche Empfehlungen). Die Banister-TRIMP-Formel ist Literatur, nicht WHOOP. `SCORING_VERSION = "1.0.0"` wird an jede Zeile geschrieben.

Alle Funktionen sind rein (keine I/O), Eingaben sind einfache Dataclasses, alle Konstanten in `ScoringConfig` (frozen dataclass, Default-Instanz `DEFAULT`).

```python
@dataclass(frozen=True)
class ScoringConfig:
    # Baseline
    baseline_min_days: int = 4          # darunter: kein Score
    baseline_full_days: int = 7         # darunter: Flag baseline_provisional
    sd_floor_ln_hrv: float = 0.05
    sd_floor_rhr: float = 1.5
    sd_floor_resp: float = 0.3
    z_clamp: float = 3.0
    # Recovery
    w_hrv: float = 0.55; w_rhr: float = 0.25; w_resp: float = 0.05; w_sleep: float = 0.15
    sleep_neutral_pct: float = 85.0; sleep_scale_pct: float = 15.0
    rec_slope: float = 1.2; rec_offset: float = 0.2
    # Strain
    trimp_y_male: float = 1.92; trimp_y_female: float = 1.67; trimp_a: float = 0.64
    hrr_floor: float = 0.25             # Minuten unter 25 % HRR zählen nicht
    max_gap_s: int = 600                # längere Lücken werden nicht überbrückt
    strain_a: float = 5.2; strain_b: float = 10.0
    fallback_base_trimp: float = 15.0
    zone_bounds_hrr: tuple = (0.50, 0.60, 0.70, 0.80, 0.90)
    zone_mid_hrr: tuple = (0.55, 0.65, 0.75, 0.85, 0.95)
    default_rhr: float = 60.0; default_max_hr: float = 190.0
    # Schlaf
    strain_need_threshold: float = 10.0; need_min_per_strain_point: float = 4.0; strain_need_cap_min: float = 45.0
    debt_weights: tuple = (0.5, 0.3, 0.2); debt_cap_min: float = 90.0
    nap_credit_cap_min: float = 60.0
    consistency_nights: int = 4; consistency_min_nights: int = 3; consistency_zero_sd_min: float = 90.0
    efficiency_default: float = 0.90; efficiency_clamp: tuple = (0.80, 0.98)
    # Stress
    stress_sd_floor: float = 3.0; stress_high_threshold: float = 2.0
    # Health Monitor
    health_window_days: int = 30; health_min_days: int = 7; health_k_sd: float = 2.0
    health_sd_floor: dict = field(default_factory=lambda: {"hrv_ln": 0.08, "resting_hr": 2.0, "respiration": 0.5, "spo2": 1.0})
    spo2_absolute_alert: float = 90.0
    # Coaching
    target_base: float = 6.0; target_per_rec: float = 0.12; target_half_band: float = 1.5
    # Healthspan
    hs_window_days: int = 30; hs_min_days: int = 14; hs_neutral: float = 0.6
    hs_best_delta: float = -6.0; hs_worst_delta: float = 10.0
    # Journal
    impact_window_days: int = 90; impact_min_per_group: int = 5
    impact_slight: float = 3.0; impact_strong: float = 8.0
```

### 5.1 Baseline

Für Tag D: Werte der Tage D−W … D−1 (W = `settings.baseline_window_days`, 14 oder 30), nur Nicht-Null-Werte. `n < baseline_min_days` → Score null, Flag `baseline_insufficient`; `n < baseline_full_days` → Flag `baseline_provisional`. Mittel μ, Standardabweichung σ (Stichprobe, n−1), `σ_eff = max(σ, floor)`. HRV wird logarithmiert: `x = ln(hrv_ms)`.

### 5.2 Recovery (1–99)

```
z_hrv  = clamp( (ln(hrv) − μ_lnhrv) / σ_lnhrv , −3, 3)
z_rhr  = clamp(−(rhr − μ_rhr) / σ_rhr       , −3, 3)
z_resp = clamp(−(resp − μ_resp) / σ_resp     , −3, 3)
s_sleep= clamp((sleep_performance − 85) / 15 , −3, 3)
C      = Σ w_i·z_i / Σ w_i       (nur verfügbare Terme, Gewichte 0,55/0,25/0,05/0,15)
recovery = clamp(round(1 + 98 / (1 + exp(−1,2·(C + 0,2)))), 1, 99)
zone: 1–33 red, 34–66 yellow, 67–99 green
```

Mindestdaten: HRV **oder** Ruhepuls von D plus Baseline dafür; sonst null. Fehlt HRV: Flag `no_hrv` (Gewichte werden renormiert). Fehlt Schlaf von D (noch nicht eingetroffen, D = heute): Recovery null, Flag `awaiting_sleep`; wird beim nächsten Lauf nachberechnet. Ruhepuls-Quelle: E8 vor E1 vor E5.

### 5.3 Strain (0–21) und Zonen

Eingaben: HF-Raster des Tages (120 s), `RHR_14` = Mittel des Ruhepulses D−13 … D (Fallback RHR von D, dann 60), `HRmax` = `settings.max_hr` → E15 → `208 − 0,7·age` (Tanaka) → 190 (Flag `max_hr_estimated` ab Stufe 3).

```
HRr_i = clamp((HR_i − RHR_14) / (HRmax − RHR_14), 0, 1)
TRIMP = Σ_i [HRr_i ≥ 0,25] · Δt_i[min] · HRr_i · 0,64 · e^(y·HRr_i)      y = 1,92 (male) | 1,67 (female)
Δt_i = Slotlänge (2 min); Lücken ≤ 10 min werden nicht interpoliert (Slots null zählen nicht).
strain = min(21, 5,2 · ln(1 + TRIMP / 10)), auf 1 Nachkommastelle
```

Zonen (eigene Annahme, HRR-basiert wie WHOOP, Prozentgrenzen nicht von WHOOP): Zone 0 < 50 %, Z1 50–60, Z2 60–70, Z3 70–80, Z4 80–90, Z5 ≥ 90 % HRR. `zone_seconds[0..5]` zählt Slots × 120 s (nur Wachzeit außerhalb `sleep_start..sleep_end` für Zone 0; Zonen 1–5 ganztägig).

Abdeckung: weniger als 8 h gültige HF-Slots am Tag → Flag `hr_series_sparse` (Score trotzdem). Keine Reihe → Fallback `strain_source='activities_fallback'`: `TRIMP = 15 + Σ_Aktivitäten Σ_z zone_s_z/60 · m_z · 0,64 · e^(y·m_z)` mit Zonenmitten `m = (0,55; 0,65; 0,75; 0,85; 0,95)` aus Garmin-Zonenzeiten (E11/E12); ohne Zonen, aber mit `avg_hr`: `HRr = HRr(avg_hr)` über die gesamte Dauer. Ohne alles: Strain null, Flag `no_hr_series`.

Aktivität: `trimp_act` = TRIMP über die Slots im Fenster `start_at … start_at + duration` (gleiche Formel; `zone_source='hr_series'`), sonst Fallback wie oben (`garmin_zones`). `strain_activity = min(21, 5,2·ln(1 + trimp_act/10))`, `strain_share_pct = 100·trimp_act / TRIMP_Tag` (max 100).

### 5.4 Schlaf

Nacht N(D) endet am Morgen D. Asleep = leicht + tief + REM (Fallback Gesamtdauer).

```
strain_add(D) = min(45, max(0, strain(D−1) − 10) · 4)                      [min]
deficit(k)    = max(0, base_need + strain_add(k) − asleep(k))              für die Nächte k = D−1, D−2, D−3
sleep_debt(D) = min(90, 0,5·deficit(D−1) + 0,3·deficit(D−2) + 0,2·deficit(D−3))   (fehlende Nächte = 0)
nap_credit(D) = min(60, nap_min(D−1))
sleep_need(D) = base_need + strain_add(D) + sleep_debt(D) − nap_credit(D)
sleep_performance = min(100, round(100 · asleep / sleep_need))
sleep_efficiency  = round(100 · asleep / in_bed);  in_bed = sleep_end − sleep_start; Fallback asleep + awake
restorative_pct   = round(100 · (deep + rem) / asleep)
```

`sleep_need_tonight_min(D)` = gleiche Formel für die Nacht D→D+1 mit `strain(D)` (Stand des Laufs), Defiziten D, D−1, D−2 und `nap_min(D)`.

Konsistenz: Nächte D−3 … D (mind. 3 mit Zeiten). Bett- und Aufwachzeit als Minuten relativ zu 12:00 Uhr lokal des Vortags (verhindert Mitternachtssprung), `sd` = Populations-Standardabweichung.
```
sleep_consistency = clamp(round(100 − ((sd_bed + sd_wake)/2) · 100/90), 0, 100)
```
Mindestdaten: ohne Schlaf von D alle Schlafwerte null (Flag `no_sleep`).

### 5.5 Coaching

```
target_mid  = 6 + 0,12 · recovery            (recovery null → letzte bekannte Recovery der letzten 2 Tage, sonst 50)
strain_target_low/high = clamp(target_mid ∓ 1,5, 0, 21)
```
Ergebnis: Rot 20 % → 8,4 (6,9–9,9), Gelb 50 % → 12,0 (10,5–13,5), Grün 80 % → 15,6 (14,1–17,1). UI-Status: unter / im / über Ziel.

Bettzeit (Funktion `bedtime(wake_time, need_min, goal_pct, efficiency)`; identische Implementierung in `web/src/lib/sleepPlanner.ts`):
```
eff = clamp(Mittel sleep_efficiency der letzten 14 Nächte / 100, 0,80, 0,98)  (Default 0,90)
time_in_bed = need_min · goal_pct/100 / eff
bedtime     = wake_time − time_in_bed, auf 5 min abgerundet (früher)
```
`wake_time` = `wake_time_weekday` (Nacht vor Mo–Fr), sonst `wake_time_weekend`. Gespeichert wird `recommended_bedtime` für `settings.sleep_goal_pct`; die UI rechnet die anderen Ziele lokal.

### 5.6 Stress-Score (0–3)

Quelle A (Garmin-Stressreihe E17, Werte 0–100, negative = null): Baseline = alle gültigen Wachslots der Tage D−14 … D−1, μ, σ (Floor 3). Slot-Score `s = clamp(1 + (x − μ)/σ, 0, 3)`. Gespeicherte Reihe `intraday_series(metric='stress')` enthält `round(s·100)` (also 0..300, damit `smallint` reicht; UI teilt durch 100).
Quelle B (Fallback ohne E17): `x = HR − RHR_14` für Wachslots ohne Aktivität (Aktivitätsfenster ausgeschlossen), gleiche Abbildung. Flag `no_stress_series`, falls keine der beiden.
Tageswert: `stress_score` = Mittel der Wach-Slot-Scores (1 Nachkommastelle); `stress_high_min` = Minuten mit s ≥ 2. Ohne Reihe, aber mit `garmin_stress_avg`: `clamp(1 + (avg − μ_tag)/max(σ_tag, 3), 0, 3)` gegen die 14-Tage-Tagesmittel. Mindestdaten: 4 Tage Baseline. Einordnung UI: 0–1 "Niedrig", 1–2 "Mittel", 2–3 "Hoch".

### 5.7 Health Monitor

Für `hrv` (ln), `resting_hr`, `respiration`, `spo2`: Baseline D−30 … D−1, mind. 7 Werte, sonst `status='insufficient'`. Normalbereich `μ ± 2·σ_eff` (Floors siehe Config; HRV-Grenzen zurück in ms umgerechnet). Status je Kennzahl: innerhalb → `ok`; außerhalb → `warn`; |z| > 3 → `alert`. Richtung: HRV nur nach unten, Ruhepuls und Atemfrequenz nur nach oben, SpO2 nur nach unten auffällig (in die "gute" Richtung immer `ok`). SpO2 < 90 % absolut → `alert`. Tagesstatus `health_status`: `alert`, wenn eine Kennzahl `alert` oder ≥ 2 `warn`; `warn` bei genau einer; `ok` wenn alle verfügbaren ok; `insufficient` wenn keine bewertbar. Ergebnis als `health_flags` (Typ `HealthFlag[]`).

### 5.8 Healthspan-Light

Fenster: letzte 30 Tage bis D, mind. 14 Tage mit Daten, sonst null. Teilwerte 0..1 (fehlende werden weggelassen, Gleichgewichtung der vorhandenen, mind. 3):
1. Schlafdauer: Anteil Nächte mit 7–9 h asleep.
2. Konsistenz: `clamp((Ø consistency − 50)/40, 0, 1)`.
3. Schritte: `clamp((Ø steps − 2000)/6000, 0, 1)` (8.000 = 1).
4. Zonen 1–3: `min(1, Minuten/Woche / 150)`.
5. Zonen 4–5: `min(1, Minuten/Woche / 75)`.
6. Ruhepuls: `clamp((75 − Ø rhr)/25, 0, 1)`.
7. VO2max (falls vorhanden): male `clamp((vo2 − 35)/20, 0, 1)`, female `clamp((vo2 − 30)/20, 0, 1)`.

`S` = Mittel. `delta = S ≥ 0,6 ? −6·(S − 0,6)/0,4 : 10·(0,6 − S)/0,6`. `healthspan_age = age + delta` (1 Nachkommastelle; ohne `age` nur `healthspan_score`). Krafttraining und Magermasse (WHOOP) fehlen mangels Daten. In der UI ausdrücklich als "Spielerei ohne medizinische Aussage" bezeichnet.

### 5.9 Journal-Impacts

Paare (Antwort an Tag d, Recovery an d+1) der letzten 90 Tage, nur aktive Fragen. `n_yes`, `n_no`; wenn eine Gruppe < 5 → `category='insufficient'`, Mittel trotzdem speichern (falls n ≥ 1). `diff = mean_yes − mean_no` (Prozentpunkte). Einordnung: |diff| < 3 → `none`; 3 ≤ |diff| < 8 → `slight_pos/neg`; ≥ 8 → `strong_pos/neg` (Vorzeichen von diff). Keine Kausalaussage; UI-Text "Zusammenhang, kein Beweis".

### 5.10 Plausibilitätsfälle (Pytest `test_scoring_plausibility.py`)

Annahmen für Strain-Fälle: RHR_14 = 50, HRmax = 200, male, Rest des Tages unter 25 % HRR.

| # | Fall | Rechnung | Erwartung |
|---|---|---|---|
| P1 | Tag ohne Sport, 60–120 min Gehen bei 30 % HRR | TRIMP 20,5–41 → 5,8–8,5 | Strain 4–9 |
| P2 | Harte 60-min-Einheit bei 75–85 % HRR plus P1-Grundlast (TRIMP 30) | TRIMP 152–197 → 14,5–15,8 | Strain 14–17 |
| P3 | 150 min bei 80 % HRR + Grundlast | TRIMP ≈ 387 → 19,1 | Strain 18–21 |
| P4 | wie P2 (80 %), female | TRIMP ≈ 147 → 14,3 | Strain 13,5–15,5 und < male-Wert |
| P5 | Recovery mit exakt durchschnittlichen Werten, Schlafleistung 85 | C = 0 → 55,8 | 50–60, gelb |
| P6 | HRV +1 SD, RHR 1 SD unter Mittel, Schlaf 100 % | C = 0,95 → 79 | 72–85, grün |
| P7 | HRV −2 SD, RHR +1,5 SD, Atemfrequenz +2 SD, Schlaf 60 % | C = −1,83 → 13 | 5–20, rot |
| P8 | Schlafbedarf: base 480, strain(D−1) 16, Defizite 60/0/30, Nap 20 | 480+24+36−20 = 520; asleep 442 | need 520, Leistung 85 |
| P9 | Konsistenz: Bettzeiten 23:00/23:10/22:50/23:00, Aufwachen stets 06:30 | sd 7,1/0 → | 94–98 |
| P10 | Stress: μ 30, σ 8; Tagesmittel 46 / 30 / 10 | | 3,0 / 1,0 / 0,0 |
| P11 | Health: RHR 58 bei μ 50, σ 2 | z = 4 | `alert`; RHR 47 → `ok` |
| P12 | Coaching: Recovery 80 | | Ziel 14,1–17,1 |
| P13 | Bettzeit: Weckzeit 06:30, need 480, 100 %, eff 0,92 | 522 min | 21:45 |
| P14 | Monotonie: höhere HF bei sonst gleichen Daten | | Strain steigt streng; Recovery fällt bei steigendem RHR |
| P15 | Fehlende Eingaben (nur RHR, kein HRV, kein Schlaf von gestern) | | kein Absturz, Flags gesetzt, Werte null oder renormiert |

---

## 6. Frontend

### 6.1 Navigation und Routen

Handy (< 1024 px): untere Tab-Leiste, 5 Einträge mit Icon + Label: **Heute** (`#/`), **Trends** (`#/trends`), **Coaching** (`#/coaching`), **Journal** (`#/journal`), **Mehr** (`#/more`: Liste mit Aktivitäten, Health & Stress, Berichte, Ereignisse, Einstellungen). Tab-Leiste mit `env(safe-area-inset-bottom)`. Desktop (≥ 1024 px): linke Seitenleiste (240 px) mit allen 9 Zielen, Inhalt max. 1100 px, Karten im 2–3-Spalten-Raster.

Routen: `#/login`, `#/`, `#/recovery/:date?`, `#/strain/:date?`, `#/sleep/:date?`, `#/trends`, `#/activities`, `#/activities/:id`, `#/coaching`, `#/journal`, `#/health`, `#/reports`, `#/events`, `#/settings`, `#/more`. Nicht angemeldet und kein Demo → Weiterleitung `#/login`. Datumsparameter Standard = heute.

### 6.2 DataSource-Interface

```ts
export interface DataSource {
  isDemo: boolean;
  getSession(): Promise<{ email: string } | null>;
  signIn(email: string, password: string): Promise<void>;   // Fehlertext deutsch
  signOut(): Promise<void>;
  getDailyRange(from: ISODate, to: ISODate): Promise<DailyMetricsRow[]>;   // order date asc
  getIntraday(date: ISODate): Promise<IntradaySeriesRow[]>;
  getActivities(from: ISODate, to: ISODate): Promise<ActivityRow[]>;      // order start_at desc
  getActivity(id: number): Promise<ActivityRow | null>;
  getSettings(): Promise<SettingsRow | null>;
  saveSettings(patch: Partial<SettingsRow>): Promise<void>;               // upsert user_id
  getJournalQuestions(): Promise<JournalQuestionRow[]>;
  upsertJournalQuestion(q: Partial<JournalQuestionRow>): Promise<void>;
  getJournalEntries(from: ISODate, to: ISODate): Promise<JournalEntryRow[]>;
  setJournalAnswer(date: ISODate, questionId: string, answer: boolean | null): Promise<void>; // null = löschen
  getJournalImpacts(): Promise<JournalImpactRow[]>;
  getEvents(from?: ISODate, to?: ISODate): Promise<EventRow[]>;          // überlappend
  saveEvent(e: Partial<EventRow>): Promise<void>;
  deleteEvent(id: string): Promise<void>;
  getLatestSyncRuns(limit: number): Promise<SyncRunRow[]>;
  getSyncState(): Promise<SyncStateRow | null>;
  getLatestProbe(): Promise<ProbeDumpRow | null>;
}
```
Supabase-Client: `createClient(import.meta.env.VITE_SUPABASE_URL, import.meta.env.VITE_SUPABASE_ANON_KEY, { auth: { persistSession: true, autoRefreshToken: true } })`. Fehlen die Variablen, zeigt die Login-Seite "Konfiguration fehlt" und nur den Demo-Schalter. In der Demo sind Schreibaktionen im Speicher möglich (gehen beim Neuladen verloren).

### 6.3 Bildschirme

**Login** (`#/login`): Logo "Puls", E-Mail, Passwort, Button "Anmelden", Fehlerzeile ("E-Mail oder Passwort falsch."), Link-Button "Demo ansehen", Fußzeile "Kein Konto? Registrierung ist deaktiviert – privates Projekt."

**Heute/Home** (`#/`): Kopf mit Datum ("Heute", "Gestern", sonst "Mo., 24.11.") und Pfeilen. Banner-Stapel (6.5). **Drei Ringe** nebeneinander (Handy: 3 × ~104 px): Schlaf (violett, `sleep_performance` %), Recovery (Zonenfarbe, `recovery` %), Strain (blau, `strain/21`, Zahl mit 1 Nachkommastelle). Tippen → Detailseite. Unter jedem Ring Gegencheck klein (`--text-3`): "Garmin 82" (Schlafscore), "BB 25–87" (Body Battery), "Ziel 10,5–13,5". **Tageszusammenfassung** (StatTiles): HRV, Ruhepuls, Atemfrequenz, Schlafdauer, Schritte, Stress-Score. **Coaching-Karte**: Strain-Ziel mit Fortschrittsbalken (aktueller Strain im Zielkorridor) und Text je Zone ("Grün: Gute Voraussetzungen für eine harte Einheit." / "Gelb: Moderat belasten." / "Rot: Heute Erholung priorisieren."), darunter "Empfohlene Bettzeit 22:15". **Marker-Hinweise**: aktive Ereignisse heute/±3 Tage als Chips ("Klausur Mathe – in 2 Tagen"); Health-Status-Chip (grüner Haken "Alle Werte im Normalbereich" / orangefarbenes "!" "1 Wert auffällig" → `#/health`). **Wochenstreifen**: 7 Mini-Balken Recovery (Farbe) und Strain. Fußzeile Näherungshinweis.

**Recovery-Detail**: großer Ring, Zone-Text, Beiträge (Balken je Eingang mit z-Wert-Richtung: HRV, Ruhepuls, Atemfrequenz, Schlafleistung; jeweils heutiger Wert vs. Baseline "Ø 14 Tage"), 30-Tage-Linie Recovery mit Farbzonen-Hintergrund (Bänder 1–33/34–66/67–99) und Ereignis-Markern, HRV- und Ruhepuls-Sparklines, Body-Battery-Gegencheck, Info-Sheet "Wie wird das berechnet?" (Text aus docs/SCORING.md, Kurzform). Zustände: `baseline_insufficient` → "Baseline wird aufgebaut: x von 4 Tagen", `awaiting_sleep` → "Wartet auf Schlafdaten".

**Strain-Detail**: Ring 0–21 mit Zonenlabel (Leicht/Moderat/Hoch/All Out), Zielkorridor als Bogenmarkierung, Tagesverlauf der Herzfrequenz (Linie, x 0–24 h, Zonenfarben als Hintergrundbänder), Zeit in Zonen (ZoneBar 1–5 + Minuten), Aktivitäten des Tages mit Strain-Anteil, 14-Tage-Balken Strain gegen Ziel. Flag `activities_fallback` → Hinweis "Ohne HF-Tagesverlauf aus Aktivitäten geschätzt".

**Schlaf-Detail**: Ring Schlafleistung, Stunden geschlafen vs. Bedarf ("7:12 von 8:20 h"), Bedarf-Aufschlüsselung (Grundbedarf + Belastung + Schlafschuld − Nickerchen), Phasen als gestapelter Balken mit Minuten und % (Wach, Leicht, Tief, REM), Erholsamer Schlaf % mit Zielbereich 40–50 %, Effizienz, Konsistenz, Bett-/Aufwachzeit, Atemfrequenz, SpO2, Garmin-Schlafscore klein. 14-Nächte-Balken Schlaf vs. Bedarf. Falls Phasen fehlen: "Phasen nicht verfügbar".

**Trends** (`#/trends`): Segment 7 / 30 / 90 Tage. Diagramme untereinander: Recovery (7-Tage-gleitender Mittelwert als Linie, Tagespunkte in Zonenfarbe), Strain (Tagesbalken mit Zielkorridor als Fläche), Schlaf (Balken asleep vs. Bedarf-Linie), HRV, Ruhepuls, Stress-Score, Schritte. **Jedes** Diagramm zeigt `EventMarkers`: eintägig gestrichelte Linie mit Typ-Icon oben, mehrtägig halbtransparentes Band; Tippen zeigt Label. Legende der Ereignistypen.

**Aktivitäten**: Liste gruppiert nach Woche (Typ-Icon, Name, Datum/Uhrzeit, Dauer, Ø/Max HF, Strain der Einheit). Detail: Kennzahlen-Kacheln, Zonenbalken (horizontal gestapelt, Z1–Z5 mit Minuten), HF-Verlauf im Aktivitätsfenster (aus Tagesreihe), Strain-Anteil am Tag, Quelle der Zonen.

**Coaching**: Karte "Strain-Ziel heute" (Korridor, aktueller Strain, Status unter/im/über), Erklärung je Recovery-Zone. **Schlafplaner**: Weckzeit (vorbelegt nach Wochentag, änderbar nur lokal), Auswahl Ziel 100 % "Höchstleistung" / 85 % "Leistung" / 70 % "Erholt genug", Ergebnis Bettzeit groß, Bedarf heute Nacht, Schlafschuld. Button "Weckzeiten in Einstellungen ändern".

**Journal**: Datumskopf (Standard: gestern, wenn vor 12 Uhr, sonst heute), Liste der aktiven Fragen mit Ja/Nein-Segment (dritter Zustand "keine Angabe"), Speichern sofort. Fragen verwalten (Text ändern, aktiv/inaktiv, neue Frage). Tab **Impacts**: je Frage Karte mit Δ Recovery ("+6 % Recovery an Folgetagen nach 'Ja'"), Balken mean_yes vs. mean_no, n, Einordnung ("Leicht positiv", "Deutlich negativ", "Kein klarer Effekt", "Noch zu wenig Daten (3/5)"), "Stand: <computed_at>", Hinweis "Zusammenhang, kein Beweis".

**Health & Stress** (`#/health`): Health-Monitor-Liste HRV, Ruhepuls, Atemfrequenz, SpO2: Wert heute, Normalbereich, Symbol (grüner Haken / orangefarbenes oder rotes Ausrufezeichen / grau "Zu wenig Daten"), 30-Tage-Sparkline mit Normalband. Hinweis: "Keine medizinische Diagnose. Bei anhaltenden Auffälligkeiten ärztlich abklären." Stress-Monitor: aktueller Tageswert 0–3 als Halbkreis-Skala, Tagesverlauf (Fläche, Farbverlauf grün → orange), Minuten "hoch", 14-Tage-Balken.

**Berichte** (`#/reports`): Segment Woche / Monat, Navigation vor/zurück. Inhalt: Ø Recovery, Ø Strain, Ø Schlaf vs. Bedarf, Vergleich zur Vorperiode (Pfeile ±), Strain je Wochentag (Balken), Zeit in HF-Zonen (gestapelt), Schlafkonsistenz, beste/schwächste Tage. **Heatmaps** (Kalendergitter, 7 Zeilen × Wochen): Recovery (Zonenfarben), Strain (Blauabstufung 5 Stufen nach Zonen), Schlafleistung (Violettabstufung); Monatsansicht zeigt zusätzlich 12-Monats-Heatmap. **Healthspan-Light**-Karte: Healthspan-Alter vs. Alter ("19,4 vs. 18"), Teilwerte als Balken, Hinweis "Spielerei ohne medizinische Aussage". Ereignis-Marker: Die Schlafkonsistenz-Sparkline zeigt die Ereignislinien wie alle Verlaufsdiagramme; in den Heatmaps trägt jeder Tag mit Ereignis einen kleinen Punkt in der Typfarbe (Tooltip nennt Typ und Label), darunter steht die Typ-Legende.

**Ereignisse** (`#/events`): Liste (Typ-Icon, Label, Zeitraum), Formular Anlegen/Bearbeiten: Typ (Klausur, Wettkampf, Reise, Krankheit, Sonstiges), Label (max 60), Start, optional Ende, Notiz; Löschen mit Bestätigung.

**Einstellungen**: Alter, Geschlecht (für TRIMP-Konstante), maximale Herzfrequenz (leer = automatisch), Grundschlafbedarf (Stunden:Minuten, 6:00–10:00), Weckzeiten Werktag/Wochenende, Schlafziel, Baseline-Fenster 14/30 Tage, Ablaufdatum Garmin-Key (Datum, mit Restlaufzeit "noch 213 Tage"). Hinweis: "Änderungen an Alter, Geschlecht, Max-HF und Baseline wirken ab dem nächsten Sync für neue Tage. Für alte Tage in GitHub Actions 'Sync' mit Modus 'rescore' starten." **Sync-Status**: letzter erfolgreicher Sync (relativ, "vor 3 Std."), Status der letzten 10 Läufe, fehlgeschlagene Endpunkte, Parser-Warnungen (Anzahl, aufklappbar), Backfill-Fortschritt (`backfill_oldest_date`). Button "Probe-Datei herunterladen" (aus `probe_dumps`, Dateiname `puls-probe-YYYY-MM-DD.json`), Abmelden, App-Version, Link "Wie wird gerechnet?".

### 6.4 Design-Tokens (`web/src/styles/tokens.css`)

```css
:root {
  --bg: #0B0B0D; --surface: #16171B; --surface-2: #1F2127; --border: #2A2D35;
  --text: #F3F4F6; --text-2: #A4A9B4; --text-3: #6C717C;
  --rec-green: #1FD67A; --rec-yellow: #F5C431; --rec-red: #FF4B4B;
  --strain: #2E8BFF; --strain-dim: #17457F;
  --sleep: #8B7BFF; --sleep-deep: #5A48E0; --sleep-rem: #B4A8FF; --sleep-light: #6F82C9; --sleep-awake: #8A8F99;
  --stress: #FF8A3D; --warn: #FF8A3D; --alert: #FF4B4B; --ok: #1FD67A;
  --event-exam: #F5C431; --event-competition: #2E8BFF; --event-travel: #3CC8C8; --event-illness: #FF4B4B; --event-other: #A4A9B4;
  --font: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --fs-hero: 44px; --fs-xl: 28px; --fs-lg: 20px; --fs-md: 16px; --fs-sm: 13px; --fs-xs: 11px;
  --fw-bold: 700; --fw-semi: 600; --fw-reg: 400;
  --sp-1: 4px; --sp-2: 8px; --sp-3: 12px; --sp-4: 16px; --sp-5: 24px; --sp-6: 32px;
  --radius: 16px; --radius-sm: 10px;
  --ring-stroke: 9px; --ring-track: #24262D;
}
```
Regeln: Zahlen `font-variant-numeric: tabular-nums`, Primärzahl groß/fett, Sekundärtext `--fs-sm` in `--text-2`, Labels in Versalien `--fs-xs` mit `letter-spacing: .08em`. Zahlenformat `Intl.NumberFormat('de-DE')` (Dezimalkomma), Uhrzeit 24 h. Mindest-Touchfläche 44 px. Kontrast Text/Hintergrund ≥ 4,5 : 1.

Komponenten (alle eigenes SVG, `viewBox`-basiert, responsiv über Container-Breite):
- `Ring({ value, max, color, label, sub })`: Kreis r = 45 in viewBox 100, Track `--ring-track`, Fortschritt per `stroke-dasharray`, Start oben, runde Enden, Wert zentriert; `value=null` → Track + "–".
- `LineChart`, `BarChart`, `StackedBar`, `AreaChart`, `Sparkline`, `Heatmap`, `ZoneBar`, `HalfGauge`: gemeinsame Props `{ data, xDomain, yDomain?, bands?, events?: EventRow[], height }`; Achsen minimal (3–5 Ticks, `--text-3`), Tippen/Hovern zeigt Tooltip (Datum + Wert). Lücken (null) unterbrechen Linien.
- `EventMarkers`: Overlay-Layer für jedes zeitbasierte Diagramm, Farben `--event-*`.

### 6.5 Leer-, Hinweis- und Fehlerzustände

| Bedingung | Anzeige |
|---|---|
| Keine `daily_metrics` | EmptyState "Noch keine Daten. Der erste Sync läuft automatisch – oder in GitHub Actions 'Sync' manuell starten." |
| `baseline_insufficient` | "Baseline wird aufgebaut (x/4 Tage). Recovery erscheint danach." |
| `baseline_provisional` | kleiner Chip "vorläufig" am Ring |
| Letzter erfolgreicher Sync > 24 h | gelbes Banner "Letzter Sync vor 31 Std. Prüfe GitHub Actions (Workflow deaktiviert? Key abgelaufen?)" |
| Letzter Lauf `auth_error` | rotes Banner "Garmin-Key ungültig oder abgelaufen – neuen Key erzeugen (Anleitung)" |
| Letzter Lauf `rate_limited`/`partial` | graue Zeile in Einstellungen, kein Banner |
| `garmin_key_expires_on` ≤ 14 Tage | gelbes Banner "Garmin-Key läuft in x Tagen ab"; abgelaufen → rot |
| `garmin_key_expires_on` leer | Hinweis in Einstellungen "Ablaufdatum eintragen" |
| Netzwerk/Supabase-Fehler | Karte "Daten konnten nicht geladen werden" + "Erneut versuchen" |
| Supabase pausiert (Fehler beim Laden) | Text zusätzlich "Supabase-Projekt evtl. pausiert – im Dashboard fortsetzen" |
| Wert null | "–" statt 0 |

Näherungshinweis [FEST]: Auf Home, Recovery-, Strain-, Schlaf-Detail und Berichten im Fuß: "Eigene Näherung – nicht identisch mit WHOOP, keine medizinischen Werte." Dazu Info-Sheet mit Formelerklärung.

### 6.6 Demo-Daten (`web/src/data/demoGenerator.ts`)

PRNG `mulberry32(20261129)`; 120 Tage bis heute; Ruhepuls 48–56, HRV ln-Normal um 70 ms, Schlaf 6,5–8,5 h mit Phasen, Recovery/Strain/Schlafleistung konsistent mit den Zonen (nicht über Python berechnet, aber plausibel), 3–5 Aktivitäten/Woche (Krafttraining, Laufen, Fußball), HF- und Stressreihen für die letzten 14 Tage, Events (Klausur vor 10 Tagen, Wettkampf vor 30, Krankheit 3 Tage vor 50, Reise vor 75), Journal-Einträge für 60 Tage mit Impacts, Sync-Runs (letzter vor 2 h, erfolgreich), Settings (Alter 18, male, Key-Ablauf in 10 Tagen, damit das Banner sichtbar ist). Gleiche Ausgabe bei jedem Aufruf (heute als Ankerdatum).

---

## 7. Automatisierung und Betrieb

### 7.1 `.github/workflows/sync.yml`

```yaml
name: Sync
on:
  schedule:
    - cron: "41 5,7,10,14,18,22 * * *"     # UTC; 6:41 Uhr MEZ zuerst (Recovery morgens)
  workflow_dispatch:
    inputs:
      mode: { type: choice, options: [sync, backfill, rescore, reparse, probe, check], default: sync }
      probe_date: { type: string, required: false, description: "YYYY-MM-DD, nur für probe" }
concurrency: { group: garmin-sync, cancel-in-progress: false }
permissions: { contents: read }             # der Sync-Job darf nichts ins Repo schreiben
jobs:
  sync:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12", cache: pip, cache-dependency-path: sync/requirements.txt }
      - run: pip install -r sync/requirements.txt
      - name: Sync ausführen
        # Eingaben laufen über Umgebungsvariablen und nicht per ${{ }} in die Shell-Zeile (kein Expression-Injection-Weg)
        run: |
          args=(--mode "${MODE:-sync}")
          if [ -n "${PROBE_DATE:-}" ]; then args+=(--date "$PROBE_DATE"); fi
          python -m sync.main "${args[@]}"
        env:
          MODE: ${{ inputs.mode || 'sync' }}
          PROBE_DATE: ${{ inputs.probe_date }}
          GARMIN_PERSONAL_API_KEY: ${{ secrets.GARMIN_PERSONAL_API_KEY }}
          SUPABASE_URL: ${{ secrets.SUPABASE_URL }}
          SUPABASE_SERVICE_ROLE_KEY: ${{ secrets.SUPABASE_SERVICE_ROLE_KEY }}
          OWNER_USER_ID: ${{ secrets.OWNER_USER_ID }}
  keepalive:                                # eigener Job: nur er hat Schreibrechte
    needs: sync
    if: always() && github.event_name == 'schedule'
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions: { contents: write }
    steps:
      - uses: actions/checkout@v4
      - name: Keepalive
        run: |
          last=$(git log -1 --format=%ct)
          if [ $(( $(date +%s) - last )) -gt $(( 45*86400 )) ]; then
            git config user.name "github-actions[bot]"
            git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
            git commit --allow-empty -m "chore: keepalive (verhindert Deaktivierung geplanter Workflows)"
            git push
          fi
```
Gegen die 60-Tage-Deaktivierung: leerer Commit, sobald der letzte Commit älter als 45 Tage ist (Repo-Aktivität setzt die Frist zurück). [ANNAHME: Commits durch `GITHUB_TOKEN` zählen als Aktivität; laut GitHub zählt Repo-Aktivität allgemein.] Zusätzlich warnt die App ab 24 h ohne Sync, und GitHub mailt bei fehlgeschlagenem Lauf (Exit 1). Der leere Commit löst `deploy.yml` nicht aus (Pfadfilter).

### 7.2 `.github/workflows/deploy.yml`

```yaml
name: Deploy
on:
  push: { branches: [main], paths: ["web/**", ".github/workflows/deploy.yml"] }
  workflow_dispatch:
permissions: { contents: read, pages: write, id-token: write }
concurrency: { group: pages, cancel-in-progress: true }
jobs:
  build:
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: web } }
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: 20, cache: npm, cache-dependency-path: web/package-lock.json }
      - run: npm ci
      - run: npm run typecheck && npm run build
        env:
          VITE_BASE: /${{ github.event.repository.name }}/
          VITE_SUPABASE_URL: ${{ vars.VITE_SUPABASE_URL }}
          VITE_SUPABASE_ANON_KEY: ${{ vars.VITE_SUPABASE_ANON_KEY }}
      - uses: actions/upload-pages-artifact@v3
        with: { path: web/dist }
  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment: { name: github-pages, url: "${{ steps.d.outputs.page_url }}" }
    steps:
      - id: d
        uses: actions/deploy-pages@v4
```
`vite.config.ts`: `base: process.env.VITE_BASE ?? '/'` (Projektseite `https://<nutzer>.github.io/<repo>/`; bei Repo `<nutzer>.github.io` wäre es `/` – in SETUP.md erwähnt). Pages-Quelle: "GitHub Actions". Anon-/Publishable-Key und URL sind Repository-**Variablen** (öffentlich by design), keine Secrets.

### 7.3 Betriebshinweise

- Supabase Free pausiert nach ca. 7 Tagen ohne Aktivität; der Sync (6×/Tag) hält es aktiv. Falls doch pausiert: im Dashboard "Restore", danach `sync` manuell.
- Key-Ablauf: Laufzeit beim Erzeugen wählen (empfohlen 1 Jahr), Ablaufdatum in den Einstellungen eintragen; Banner ab 14 Tage vorher; Garmin mailt ca. 1 Woche vorher. Wechsel: neuen Key erzeugen, Secret ersetzen, Datum aktualisieren, `check` starten.
- Speicherbedarf: ~ 3 KB `daily_metrics` + ~ 4 KB `intraday_series` pro Tag + Rohdaten; 3 Jahre ≪ 500 MB Free-Limit.

---

## 8. Setup-Anleitung (`docs/SETUP.md`, Deutsch)

Gliederung (jeder Schritt mit genauen Klickpfaden, erwarteter Anzeige und "Wenn es nicht klappt"):
1. **Überblick**: was entsteht, zwei Konten, Kosten 0 €, Zeitbedarf ca. 45 min, Datenschutz-Kurzfassung (Code öffentlich, Daten privat).
2. **GitHub-Konto und Repo**: Konto anlegen, Repo aus dem gelieferten Code erstellen (öffentlich, Name z. B. `puls`), Actions aktivieren.
3. **Supabase-Projekt**: Konto, neues Projekt (Region Frankfurt `eu-central-1`), Datenbankpasswort sicher speichern.
4. **SQL ausführen**: SQL Editor → Inhalt von `supabase/schema.sql` einfügen → Run; Kontrolle unter Table Editor (12 Tabellen, RLS "enabled").
5. **Benutzer anlegen und Sign-ups sperren**: Authentication → Users → "Add user" (E-Mail + Passwort, "Auto confirm"); User-ID (UUID) kopieren; Authentication → Sign In / Providers → Email → "Allow new users to sign up" aus.
6. **Schlüssel aus Supabase**: Project URL, Anon/Publishable Key (öffentlich), Service-Role/Secret Key (geheim!). Erklärung, welcher wohin gehört.
7. **Garmin-Personal-API-Key**: Garmin Connect Web → `connect.garmin.com/app/settings/personalApiToken` → Key erzeugen, Laufzeit 1 Jahr, Key sofort kopieren (wird nur einmal gezeigt), Ablaufdatum notieren.
8. **GitHub-Secrets** (Settings → Secrets and variables → Actions → Secrets): `GARMIN_PERSONAL_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `OWNER_USER_ID`.
9. **GitHub-Variablen** (gleiche Seite, Tab Variables): `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.
10. **GitHub Pages aktivieren**: Settings → Pages → Source "GitHub Actions"; Workflow "Deploy" manuell starten; URL notieren.
11. **Verbindungstest**: Actions → Sync → Run workflow → Modus `check`; alle Häkchen grün.
12. **Erster Sync**: Modus `sync` (Backfill, kann über mehrere Läufe gehen); in der App Einstellungen → Sync-Status beobachten.
13. **Seite öffnen und einrichten**: anmelden, Einstellungen ausfüllen (Alter, Geschlecht, Schlafbedarf, Weckzeiten, Key-Ablaufdatum), danach Modus `rescore` einmal starten.
14. **Handy-Installation**: iPhone Safari → Teilen → "Zum Home-Bildschirm"; Android Chrome → Menü → "App installieren".
15. **Fehlersuche**: Tabelle Symptom → Ursache → Lösung (Login klappt nicht; leere Seite/404 → `base`-Pfad/Pages-Quelle; "Key ungültig"; Sync-Banner > 24 h → Workflow deaktiviert → Actions → "Enable workflow"; Supabase pausiert; Werte fehlen/komisch → Modus `probe` mit Datum starten, in der App "Probe-Datei herunterladen" und an Claude schicken; Rate-Limit → warten, nichts tun).
16. **Wartung**: Key jährlich erneuern, Ablaufdatum aktualisieren; was die Keepalive-Commits sind.

---

## 9. Teststrategie

### 9.1 Python (`sync/tests/`, `pytest`, ohne Netz)

- `test_scoring_*.py`: alle Plausibilitätsfälle P1–P15, Randfälle (leere Listen, nur None, eine Baseline-Zahl, σ = 0 → Floor greift), Determinismus (zweimal gleiches Ergebnis).
- `test_parse.py` mit Fixtures `sync/tests/fixtures/`: `shape_a/` (Kandidaten-Erstnamen), `shape_b/` (alternative Namen, ms statt s, String-Zahlen, Objekt statt Liste), `garbage/` (`{}`, `[]`, `null`, `"text"`, negative Stresswerte, Ausreißer). Erwartung: korrekte Werte für a und b, für garbage nur `None` plus Warnungen, nie eine Exception. Ordner `real/` ist vorgesehen für spätere echte Probe-Dateien (Test wird übersprungen, wenn leer).
- `test_pipeline.py`: Garmin-Client und PostgREST per Stub (Muster `StubSession` des Garmin-Clients); prüft Fenster (erster Lauf rückwärts in 31-Tage-Blöcken, Stopp nach 2 leeren Blöcken, Normallauf 3 Tage), Merge (Ausfall eines Endpunkts überschreibt keine Werte), 401 → einmal Refresh dann `auth_error`, 429 → keine weiteren Requests und kein Retry, Idempotenz (zweiter Lauf ergibt identische Upsert-Nutzlasten), Redaktion (Key/Token erscheinen in keinem Log-Record und keinem `error_text`).
- `test_contract.py`: Spaltengleichheit SQL ↔ `models.py` ↔ `db.ts`.
- `test_probe.py`: Redaktion von E-Mail/GPS-Schlüsseln, Kürzung.

### 9.2 Frontend

- `npm run typecheck` (`tsc --noEmit`, strict) und `npm run build` ohne Fehler und Warnungen über Typen.
- Unit-Test-Skript ohne Zusatzbibliothek (`node --test` auf kompilierte `lib/`-Funktionen, z. B. via `tsc -p tsconfig.test.json`): `sleepPlanner.bedtime` muss Fall P13 und zwei weitere Vektoren aus `sync/tests/vectors/bedtime.json` exakt treffen (gemeinsame Testvektoren für Python und TS).
- Demo-Screenshots: `npm run preview` + Playwright-Skript (Entwicklungswerkzeug, nicht im Bundle) öffnet `?demo` in 390 × 844 und 1280 × 800 für alle Routen und speichert PNGs unter `docs/screenshots/`; keine Konsolenfehler erlaubt.

### 9.3 Abnahmekriterien (Checkliste für den unabhängigen Prüfer)

Auftrag:
- [ ] A1 Die Seite ist nach WHOOP aufgebaut: untere Tab-Leiste, Home mit drei Ringen Schlaf/Recovery/Strain, jede mit Detailseite.
- [ ] A2 Datenabruf läuft ohne manuelles Zutun (Zeitplan in `sync.yml`, ≥ 4 Läufe/Tag).
- [ ] A3 Nur ein Nutzer: Login nötig, Registrierung in der Anleitung deaktiviert, RLS an allen 12 Tabellen.
- [ ] A4 Mobile Ansicht 390 px ohne horizontales Scrollen; gleiche Daten auf allen Geräten (Daten nur aus Supabase, kein lokaler Datenbestand außer Session).

Interview-Entscheidungen:
- [ ] I1 Online-Seite mit Login (Supabase Auth) plus Auto-Abruf mehrmals täglich (6 Cron-Zeiten).
- [ ] I2 Nur GitHub (Pages + Actions) und Supabase; kein Vercel, kein Server; `docs/SETUP.md` auf Deutsch mit allen 16 Abschnitten aus Kapitel 8.
- [ ] I3 Recovery, Strain, Schlafleistung werden in `scoring.py` selbst berechnet; Body Battery und Garmin-Schlafscore erscheinen klein als Gegencheck auf Home und in den Details.
- [ ] I4a Coaching: Strain-Zielkorridor abhängig von Recovery; Schlafplaner mit Bettzeit aus Weckzeit, Bedarf und Ziel 100/85/70 %.
- [ ] I4b Journal mit täglichen Ja/Nein-Fragen (8 Standardfragen, verwaltbar) und Impacts-Ansicht mit Differenz, n und Einordnung.
- [ ] I4c Stress-Monitor 0–3 gegen 14-Tage-Baseline (Tageswert + Verlauf) und Health-Monitor für HRV, Ruhepuls, Atemfrequenz, SpO2 mit Normalbereich und Haken/Ausrufezeichen.
- [ ] I4d Wochen- und Monatsbericht mit Heatmaps (Recovery, Strain, Schlaf) und Healthspan-Light mit Spielerei-Hinweis.
- [ ] I5 Ereignis-Marker (Klausur, Wettkampf, Reise, Krankheit) verwaltbar und in **allen** Trend-Diagrammen sichtbar; PWA installierbar (Manifest, Service Worker, Icons; Lighthouse "installable").
- [ ] I6 Kein Kraft-Logbuch, kein CSV-Export vorhanden.
- [ ] I7 Dunkles Design gemäß Tokens, alle UI-Texte Deutsch, Handy zuerst, Desktop mit Seitenleiste.
- [ ] I8 Kein EKG, Blutdruck, Bluttests, keine sozialen Funktionen, kein Women's Health (keine Aufrufe der Menstrual-Endpunkte).

Recherche-Risiken:
- [ ] R1 Key-Ablaufdatum einstellbar, Banner ab 14 Tagen vorher.
- [ ] R2 Keepalive-Job (eigener Job mit `contents: write`) vorhanden; Banner bei > 24 h ohne erfolgreichen Sync.
- [ ] R3 Supabase-Pausierung in SETUP.md und Fehlerzustand erwähnt.
- [ ] R4 Service-Role- und Garmin-Key nur als Secrets; Anon-Key als Variable; keine Geheimnisse oder Gesundheitswerte in Logs (Test 9.1).
- [ ] R5 429 wird nicht automatisch wiederholt (Test).
- [ ] R6 Defensiver Parser mit Kandidaten, Plausibilitätsgrenzen und Warnungen; `probe`-Modus liefert herunterladbare Datei.
- [ ] R7 Alle Formeln in `ScoringConfig` zentral; UI-Hinweis "Näherung" auf allen Score-Seiten; `docs/SCORING.md` kennzeichnet Annahmen.
- [ ] R8 Erster Lauf füllt Historie rückwärts in 31-Tage-Blöcken; Normallauf lädt 3 Tage nach.
- [ ] R9 Demo-Modus per `?demo` und Login-Schalter ohne Backend; alle Bildschirme zeigen Inhalte.
- [ ] R10 `pytest`, `typecheck`, `build` grün; Plausibilitätsfälle P1–P15 bestehen.

---

## 10. Risiken und offene Punkte (nach Schwere)

| # | Schwere | Risiko | Gegenmaßnahme |
|---|---|---|---|
| 1 | Hoch | JSON-Feldnamen der Garmin-Antworten unbekannt; Scores bleiben leer oder falsch | Kandidatenlisten, Plausibilitätsgrenzen, Warnungen mit Schlüsselnamen in `sync_runs`; `probe`-Modus + Download; `raw_payloads` + Modus `reparse` erlaubt Korrektur ohne neuen Abruf; Parser-Fixtures mit echten Proben nachziehen |
| 2 | Hoch | Einzelne Endpunkte (z. B. Tages-HF, HRV) im Personal API nicht verfügbar oder anders | Fallback-Ketten (E8→E1→E5 für RHR, E6→E7→E5 für HRV, Strain-Fallback aus Aktivitäten, Stress aus HF); Endpunkt-Deaktivierung nach wiederholtem 403/404 |
| 3 | Hoch | Scores weichen stark von WHOOP ab | ehrliche Kennzeichnung in UI und Docs; Konstanten zentral; Plausibilitätstests; `rescore` nach Anpassung |
| 4 | Mittel | Rate Limits unbekannt; Backfill löst 429 aus | Budget 600 Requests/Lauf, Pause 0,4 s, Abbruch bei 429 ohne Retry, Fortsetzung im nächsten Lauf; Range-Endpunkte für alte Historie, Tages-Endpunkte schrittweise |
| 5 | Mittel | Key läuft ab, Sync fällt still aus | Ablaufdatum-Einstellung, Banner 14 Tage vorher, `auth_error`-Banner, Exit 1 → GitHub-Mail, Garmin-Mail |
| 6 | Mittel | Geplanter Workflow wird nach 60 Tagen deaktiviert | Keepalive-Commit ab 45 Tagen; Banner > 24 h; Anleitung "Enable workflow" |
| 7 | Mittel | Öffentliche Actions-Logs/Artefakte geben Gesundheitsdaten preis | Log-Regeln, `redact()`, Test; Probe in `probe_dumps` statt Artefakt |
| 8 | Mittel | Zeitzonen/Datumszuordnung (GMT vs. lokal, Nacht über Mitternacht) | Konvention 3.1, Zeitstempelregeln 4.5, Tests mit Sommer-/Winterzeitwechsel (29.03./25.10.) |
| 9 | Niedrig | Historie reicht nicht für Baseline (neue Uhr) | Mindestdaten 4 Tage, "vorläufig"-Kennzeichnung, Leerzustand "Baseline wird aufgebaut" |
| 10 | Niedrig | Supabase pausiert / neue Key-Typen (`sb_secret_`, `sb_publishable_`) | regelmäßiger Sync; Header-Regel 2.4 und Prüfung in `check.py`; SETUP.md nennt beide Key-Varianten |
| 11 | Niedrig | GitHub-Cron verspätet sich (üblich bei Last) | 6 Läufe am Tag, ungerade Minute 41; Recovery wird spätestens im nächsten Lauf ergänzt |
| 12 | Niedrig | Journal-Impacts mit wenigen Daten irreführend | Mindestens 5 je Gruppe, n sichtbar, "Zusammenhang, kein Beweis" |

Offene Punkte (durch erste Probe-Datei zu klären): genaue Feldnamen aller Endpunkte E1–E17; Existenz von E17; Auflösung der HF-Reihe; ob `sleep-summaries` Phasen enthält (dann Tagesabrufe im Backfill sparen); wie weit die Historie zurückreicht; ob Garmin-Daten lokale oder GMT-Kalenderdaten verwenden.
