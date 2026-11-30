// Vertrag zu supabase/schema.sql (SPEC.md Abschnitt 3.3). Spaltennamen 1:1 – Test sync/tests/test_contract.py gleicht sie ab.
// PostgREST-Abbildung: date -> "YYYY-MM-DD", timestamptz -> ISO-String, time -> "HH:MM:SS", Zahlen -> number, jsonb -> Objekt.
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
