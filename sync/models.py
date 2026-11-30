"""Spaltenlisten je Tabelle (Vertrag zu supabase/schema.sql und web/src/types/db.ts).

SPEC 3.3: Die Spaltennamen hier sind 1:1 die der SQL-Tabellen. `test_contract.py` gleicht
SQL <-> models.py <-> db.ts ab (Namen und SQL-Typen). Reihenfolge = Reihenfolge im SQL.

Die Typen (Werte von `*_TYPES`) sind die SQL-Basistypen; `supa.normalize_row` nutzt sie, um Werte
passend zu serialisieren (PostgREST lehnt `52.0` fuer smallint/integer ab).
"""

from __future__ import annotations

from typing import Final

INT_TYPES: Final = frozenset({"smallint", "integer", "bigint"})
FLOAT_TYPES: Final = frozenset({"real"})
INT_ARRAY_TYPES: Final = frozenset({"integer[]", "smallint[]"})

SETTINGS_TYPES: Final[dict[str, str]] = {
    "user_id": "uuid", "age": "smallint", "sex": "text", "max_hr": "smallint",
    "base_sleep_need_min": "smallint", "wake_time_weekday": "time", "wake_time_weekend": "time",
    "sleep_goal_pct": "smallint", "garmin_key_expires_on": "date",
    "baseline_window_days": "smallint", "timezone": "text", "updated_at": "timestamptz",
}

DAILY_METRICS_TYPES: Final[dict[str, str]] = {
    "user_id": "uuid", "date": "date",
    # Garmin-Rohgroessen
    "resting_hr": "smallint", "hrv_ms": "real", "hrv_weekly_avg_ms": "real", "hrv_status": "text",
    "respiration_rate": "real", "spo2_avg": "real", "spo2_min": "real",
    "steps": "integer", "distance_m": "integer", "active_kcal": "integer",
    "body_battery_min": "smallint", "body_battery_max": "smallint",
    "body_battery_charged": "smallint", "body_battery_drained": "smallint",
    "garmin_sleep_score": "smallint", "garmin_stress_avg": "smallint", "garmin_stress_max": "smallint",
    "vo2max": "real", "garmin_fitness_age": "real",
    "sleep_start": "timestamptz", "sleep_end": "timestamptz",
    "sleep_asleep_min": "smallint", "sleep_light_min": "smallint", "sleep_deep_min": "smallint",
    "sleep_rem_min": "smallint", "sleep_awake_min": "smallint", "sleep_in_bed_min": "smallint",
    "nap_min": "smallint",
    # abgeleitete Werte (scoring.py)
    "sleep_need_min": "smallint", "sleep_debt_min": "smallint", "sleep_performance": "smallint",
    "sleep_efficiency": "smallint", "sleep_consistency": "smallint", "restorative_pct": "smallint",
    "recovery": "smallint", "recovery_zone": "text", "trimp": "real", "strain": "real",
    "strain_source": "text", "zone_seconds": "integer[]", "stress_score": "real",
    "stress_high_min": "smallint", "health_status": "text", "health_flags": "jsonb",
    "strain_target_low": "real", "strain_target_high": "real", "sleep_need_tonight_min": "smallint",
    "recommended_bedtime": "time", "healthspan_score": "real", "healthspan_age": "real",
    "baseline": "jsonb", "data_flags": "text[]", "scoring_version": "text",
    "raw_updated_at": "timestamptz", "scored_at": "timestamptz",
}

INTRADAY_SERIES_TYPES: Final[dict[str, str]] = {
    "user_id": "uuid", "date": "date", "metric": "text", "start_at": "timestamptz",
    "step_sec": "smallint", "values": "smallint[]",
}

ACTIVITIES_TYPES: Final[dict[str, str]] = {
    "user_id": "uuid", "garmin_activity_id": "bigint", "date": "date", "start_at": "timestamptz",
    "name": "text", "type_key": "text", "duration_s": "integer", "avg_hr": "smallint",
    "max_hr": "smallint", "kcal": "integer", "distance_m": "real", "zone_seconds": "integer[]",
    "zone_source": "text", "trimp": "real", "strain_activity": "real", "strain_share_pct": "real",
    "raw_updated_at": "timestamptz",
}

JOURNAL_QUESTIONS_TYPES: Final[dict[str, str]] = {
    "id": "uuid", "user_id": "uuid", "key": "text", "text": "text", "active": "boolean",
    "sort": "smallint", "created_at": "timestamptz",
}

JOURNAL_ENTRIES_TYPES: Final[dict[str, str]] = {
    "user_id": "uuid", "date": "date", "question_id": "uuid", "answer": "boolean",
    "updated_at": "timestamptz",
}

JOURNAL_IMPACTS_TYPES: Final[dict[str, str]] = {
    "user_id": "uuid", "question_id": "uuid", "n_yes": "smallint", "n_no": "smallint",
    "mean_yes": "real", "mean_no": "real", "diff": "real", "category": "text",
    "window_days": "smallint", "computed_at": "timestamptz",
}

EVENTS_TYPES: Final[dict[str, str]] = {
    "id": "uuid", "user_id": "uuid", "start_date": "date", "end_date": "date", "type": "text",
    "label": "text", "note": "text", "created_at": "timestamptz",
}

SYNC_RUNS_TYPES: Final[dict[str, str]] = {
    "id": "bigint", "user_id": "uuid", "started_at": "timestamptz", "finished_at": "timestamptz",
    "mode": "text", "status": "text", "days_fetched": "integer", "days_scored": "integer",
    "garmin_requests": "integer", "endpoints_failed": "jsonb", "parse_warnings": "jsonb",
    "error_text": "text",
}

SYNC_STATE_TYPES: Final[dict[str, str]] = {
    "user_id": "uuid", "backfill_complete": "boolean", "backfill_oldest_date": "date",
    "detail_cursor_date": "date", "disabled_endpoints": "jsonb", "last_success_at": "timestamptz",
}

RAW_PAYLOADS_TYPES: Final[dict[str, str]] = {
    "user_id": "uuid", "endpoint": "text", "date": "date", "fetched_at": "timestamptz",
    "payload": "jsonb",
}

PROBE_DUMPS_TYPES: Final[dict[str, str]] = {
    "id": "bigint", "user_id": "uuid", "for_date": "date", "created_at": "timestamptz",
    "payload": "jsonb",
}

# Tabellenname -> {Spalte: SQL-Basistyp}
TABLE_TYPES: Final[dict[str, dict[str, str]]] = {
    "settings": SETTINGS_TYPES,
    "daily_metrics": DAILY_METRICS_TYPES,
    "intraday_series": INTRADAY_SERIES_TYPES,
    "activities": ACTIVITIES_TYPES,
    "journal_questions": JOURNAL_QUESTIONS_TYPES,
    "journal_entries": JOURNAL_ENTRIES_TYPES,
    "journal_impacts": JOURNAL_IMPACTS_TYPES,
    "events": EVENTS_TYPES,
    "sync_runs": SYNC_RUNS_TYPES,
    "sync_state": SYNC_STATE_TYPES,
    "raw_payloads": RAW_PAYLOADS_TYPES,
    "probe_dumps": PROBE_DUMPS_TYPES,
}

SETTINGS_COLUMNS: Final = tuple(SETTINGS_TYPES)
DAILY_METRICS_COLUMNS: Final = tuple(DAILY_METRICS_TYPES)
INTRADAY_SERIES_COLUMNS: Final = tuple(INTRADAY_SERIES_TYPES)
ACTIVITIES_COLUMNS: Final = tuple(ACTIVITIES_TYPES)
JOURNAL_QUESTIONS_COLUMNS: Final = tuple(JOURNAL_QUESTIONS_TYPES)
JOURNAL_ENTRIES_COLUMNS: Final = tuple(JOURNAL_ENTRIES_TYPES)
JOURNAL_IMPACTS_COLUMNS: Final = tuple(JOURNAL_IMPACTS_TYPES)
EVENTS_COLUMNS: Final = tuple(EVENTS_TYPES)
SYNC_RUNS_COLUMNS: Final = tuple(SYNC_RUNS_TYPES)
SYNC_STATE_COLUMNS: Final = tuple(SYNC_STATE_TYPES)
RAW_PAYLOADS_COLUMNS: Final = tuple(RAW_PAYLOADS_TYPES)
PROBE_DUMPS_COLUMNS: Final = tuple(PROBE_DUMPS_TYPES)

TABLE_COLUMNS: Final[dict[str, tuple[str, ...]]] = {t: tuple(c) for t, c in TABLE_TYPES.items()}

# Primaerschluessel je Tabelle (PostgREST `on_conflict`)
CONFLICT_KEYS: Final[dict[str, tuple[str, ...]]] = {
    "settings": ("user_id",),
    "daily_metrics": ("user_id", "date"),
    "intraday_series": ("user_id", "date", "metric"),
    "activities": ("user_id", "garmin_activity_id"),
    "journal_questions": ("user_id", "key"),
    "journal_impacts": ("user_id", "question_id"),
    "raw_payloads": ("user_id", "endpoint", "date"),
    "sync_state": ("user_id",),
}

# Spalten, die nur der Sync schreibt und die beim Zusammenfuehren mit der alten Zeile
# "neuer Nicht-Null-Wert gewinnt" gelten (alles ausser Schluessel).
DAILY_KEY_COLUMNS: Final = ("user_id", "date")

# Tabellen mit Frontend-Schreibzugriff (Nutzereingaben); der Sync schreibt dort nur beim Anlegen.
USER_INPUT_TABLES: Final = ("settings", "journal_questions", "journal_entries", "events")

# Tabellen, die im Frontend gelesen werden duerfen. raw_payloads: nur Service-Role.
FRONTEND_READABLE_TABLES: Final = tuple(t for t in TABLE_TYPES if t != "raw_payloads")

# Standardfragen des Journals (SPEC 3.2, Ersteinrichtung)
DEFAULT_JOURNAL_QUESTIONS: Final[tuple[tuple[str, str], ...]] = (
    ("alcohol", "Alkohol getrunken?"),
    ("late_caffeine", "Koffein nach 14 Uhr?"),
    ("screen_in_bed", "Handy im Bett genutzt?"),
    ("late_meal", "Weniger als 2 Stunden vor dem Schlafen gegessen?"),
    ("strength", "Krafttraining gemacht?"),
    ("felt_stressed", "Gestresst gefühlt?"),
    ("sick", "Krank oder angeschlagen?"),
    ("late_bed", "Nach 23 Uhr ins Bett?"),
)
