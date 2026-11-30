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
revoke all on all sequences in schema public from anon;
-- Supabase vergibt auf neue Tabellen standardmäßig alle Rechte an "authenticated". Erst entziehen, dann gezielt vergeben:
-- Die App darf berechnete Daten nur lesen, nur die vier Eingabe-Tabellen darf sie schreiben.
revoke all on all tables in schema public from authenticated;
revoke all on all sequences in schema public from authenticated;
grant select on public.daily_metrics, public.intraday_series, public.activities, public.journal_impacts,
                public.sync_runs, public.sync_state, public.probe_dumps to authenticated;
grant select, insert, update, delete on public.settings, public.journal_questions,
                public.journal_entries, public.events to authenticated;
-- Der Sync läuft mit dem Service-Role-Schlüssel und braucht ausdrücklich Rechte (RLS umgeht er, Tabellenrechte nicht).
grant usage on schema public to service_role;
grant all on all tables in schema public to service_role;
grant all on all sequences in schema public to service_role;

create or replace function public.touch_updated_at() returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end $$;
drop trigger if exists settings_touch on public.settings;
create trigger settings_touch before update on public.settings for each row execute function public.touch_updated_at();
drop trigger if exists journal_entries_touch on public.journal_entries;
create trigger journal_entries_touch before update on public.journal_entries for each row execute function public.touch_updated_at();
