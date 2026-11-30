"""Ablauf eines Sync-Laufs (SPEC 4.3): holen -> parsen -> zusammenfuehren -> bewerten -> schreiben.

Modi: `sync` (Standard, inkl. Backfill-Fortsetzung), `backfill`, `rescore` (kein Garmin-Abruf),
`reparse` (aus `raw_payloads`, kein Garmin-Abruf). `probe` und `check` liegen in probe.py/check.py.

Logs: nur Modus, Fenster, Zaehlungen, Endpunkt + Status, fehlende Feldnamen - nie Gesundheitswerte.
"""

from __future__ import annotations

import logging
import time as _time
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

from . import models
from . import parse as P
from . import scoring as S
from .config import (
    DEFAULT_SYNC_CONFIG, Env, SyncConfig, install_redaction, redact, safe_error, token_cache_path,
)
from .garmin import ENDPOINTS, AuthFailed, CallResult, GarminSession, GarminUnavailable
from .supa import SupabaseError, SupaClient, date_between, decode_row

_LOGGER = logging.getLogger("sync.pipeline")
UTC = timezone.utc

SUCCESS, PARTIAL, AUTH_ERROR, RATE_LIMITED, FAILED = "success", "partial", "auth_error", "rate_limited", "failed"

# Rohspalten von daily_metrics (alles, was von Garmin stammt) - Grundlage fuer "hat Daten" und Aenderungserkennung
RAW_COLUMNS: tuple[str, ...] = tuple(
    c for c in models.DAILY_METRICS_COLUMNS
    if models.DAILY_METRICS_COLUMNS.index(c) >= models.DAILY_METRICS_COLUMNS.index("resting_hr")
    and models.DAILY_METRICS_COLUMNS.index(c) <= models.DAILY_METRICS_COLUMNS.index("nap_min")
)
DETAIL_ENDPOINT_COST = 4          # E5 + E8 + (E17) + gelegentlich E7/E10 je Tag
DAILY_STRESS_KEY = "daily_stress"


# --------------------------------------------------------------------------------------
# Datentypen
# --------------------------------------------------------------------------------------
@dataclass
class StateRec:
    backfill_complete: bool = False
    oldest: date | None = None
    cursor: date | None = None
    disabled: dict[str, str] = field(default_factory=dict)
    last_success: datetime | None = None

    @classmethod
    def from_row(cls, row: dict[str, Any] | None) -> "StateRec":
        if not row:
            return cls()
        r = decode_row("sync_state", row)
        disabled = r.get("disabled_endpoints")
        return cls(bool(r.get("backfill_complete")), r.get("backfill_oldest_date"),
                   r.get("detail_cursor_date"), dict(disabled) if isinstance(disabled, dict) else {},
                   r.get("last_success_at"))

    def to_row(self, owner: str) -> dict[str, Any]:
        return {"user_id": owner, "backfill_complete": self.backfill_complete,
                "backfill_oldest_date": self.oldest, "detail_cursor_date": self.cursor,
                "disabled_endpoints": self.disabled, "last_success_at": self.last_success}


@dataclass
class Collected:
    """Alles, was in diesem Lauf geparst wurde (noch nicht mit der DB zusammengefuehrt)."""
    partials: dict[date, dict[str, dict[str, Any]]] = field(default_factory=dict)   # Tag -> Endpunkt -> Spalten
    series: dict[tuple[str, date], list[int | None]] = field(default_factory=dict)  # (hr|stress_raw|body_battery, Tag)
    activities: dict[int, dict[str, Any]] = field(default_factory=dict)
    touched: set[date] = field(default_factory=set)
    raw: list[dict[str, Any]] = field(default_factory=list)
    max_hr: float | None = None

    def add(self, parsed: P.Parsed | None) -> None:
        if parsed is None:
            return
        for d, cols in parsed.days.items():
            if cols:
                self.partials.setdefault(d, {}).setdefault(parsed.endpoint, {}).update(cols)
                self.touched.add(d)
        for key, raster in parsed.series.items():
            self.series[key] = raster
            self.touched.add(key[1])
        for act in parsed.activities:
            prev = self.activities.get(act["garmin_activity_id"], {})
            merged = {**prev, **{k: v for k, v in act.items() if v is not None}}
            self.activities[act["garmin_activity_id"]] = merged
            self.touched.add(act["date"])
        if "max_hr" in parsed.scalars:
            self.max_hr = float(parsed.scalars["max_hr"])

    def has(self, day: date, column: str) -> bool:
        return any(cols.get(column) is not None for cols in self.partials.get(day, {}).values())


@dataclass
class RunResult:
    status: str
    exit_code: int
    run_id: int | None = None
    days_fetched: int = 0
    days_scored: int = 0
    requests: int = 0
    endpoints_failed: dict[str, str] = field(default_factory=dict)
    error_text: str | None = None
    parse_warnings: list[dict[str, Any]] = field(default_factory=list)


def route_parse(endpoint: str, payload: Any, day: date, ctx: P.ParseCtx) -> P.Parsed | None:
    """Gemeinsamer Parse-Weg fuer Abruf und `reparse` (Endpunktname -> Parser)."""
    table: dict[str, Callable[[], P.Parsed]] = {
        P.EP_DAILY_SUMMARIES: lambda: P.parse_daily_summaries(payload, ctx),
        P.EP_STEPS: lambda: P.parse_steps(payload, ctx),
        P.EP_STRESS_SUMMARY: lambda: P.parse_stress_summary(payload, ctx),
        P.EP_SLEEP_SUMMARIES: lambda: P.parse_sleep_summaries(payload, ctx),
        P.EP_SLEEP: lambda: P.parse_sleep(payload, ctx, day),
        P.EP_HRV_SUMMARIES: lambda: P.parse_hrv_summaries(payload, ctx),
        P.EP_HRV: lambda: P.parse_hrv_day(payload, ctx, day),
        P.EP_HEART_RATE: lambda: P.parse_heart_rate_day(payload, ctx, day),
        P.EP_BODY_BATTERY: lambda: P.parse_body_battery(payload, ctx),
        P.EP_SPO2: lambda: P.parse_spo2_day(payload, ctx, day),
        P.EP_ACTIVITIES: lambda: P.parse_activities(payload, ctx),
        P.EP_VO2MAX: lambda: P.parse_vo2max(payload, ctx),
        P.EP_FITNESS_AGE: lambda: P.parse_fitness_age(payload, ctx),
        P.EP_HR_ZONES: lambda: P.parse_hr_zones(payload, ctx),
        P.EP_DAILY_STRESS: lambda: P.parse_stress_day(payload, ctx, day),
    }
    fn = table.get(endpoint)
    return fn() if fn else None


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) <= 1e-4 * max(1.0, abs(float(a)))
        except (TypeError, ValueError):
            return False
    return a == b


def _merge_windows(windows: Iterable[tuple[date, date]]) -> list[tuple[date, date]]:
    out: list[tuple[date, date]] = []
    for s, e in sorted(windows):
        if out and s <= out[-1][1] + timedelta(days=1):
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def _settings_record(row: dict[str, Any] | None) -> S.SettingsRecord:
    if not row:
        return S.SettingsRecord()
    r = decode_row("settings", row)
    rec = S.SettingsRecord()
    rec.age = r.get("age")
    rec.sex = r.get("sex") or "male"
    rec.max_hr = r.get("max_hr")
    rec.base_sleep_need_min = r.get("base_sleep_need_min") or 480
    rec.wake_time_weekday = r.get("wake_time_weekday") or time(6, 30)
    rec.wake_time_weekend = r.get("wake_time_weekend") or time(8, 30)
    rec.sleep_goal_pct = r.get("sleep_goal_pct") or 100
    rec.baseline_window_days = r.get("baseline_window_days") or 14
    rec.timezone = r.get("timezone") or "Europe/Berlin"
    return rec


# --------------------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------------------
class Pipeline:
    def __init__(
        self,
        env: Env,
        *,
        cfg: SyncConfig = DEFAULT_SYNC_CONFIG,
        scoring_cfg: S.ScoringConfig = S.DEFAULT,
        supa: SupaClient | None = None,
        garmin_factory: Callable[[], GarminSession] | None = None,
        clock: Callable[[], datetime] | None = None,
        sleep: Callable[[float], None] = _time.sleep,
    ) -> None:
        self.env = env
        self.cfg = cfg
        self.scfg = scoring_cfg
        self.owner = env.owner_id
        self.supa = supa or SupaClient(env.supabase_url, env.service_key, env.owner_id,
                                       sleep=sleep, retry_delays=cfg.supabase_retry_delays_s)
        self._sleep = sleep
        self._garmin_factory = garmin_factory or (
            lambda: GarminSession(env.garmin_key, cfg, token_cache=token_cache_path(), sleep=sleep))
        self.clock = clock or (lambda: datetime.now(UTC))
        # Laufzustand
        self.mode = "sync"
        self.run_id: int | None = None
        self.failed: dict[str, str] = {}
        self.settings = S.SettingsRecord()
        self.state = StateRec()
        self.tz = ZoneInfo("Europe/Berlin")
        self.ctx = P.ParseCtx(self.tz)
        self.col = Collected()
        self.detail_days: set[date] = set()
        self.recent_days: set[date] = set()
        self.g: GarminSession | None = None
        self._e17_streak = 0
        self._existing_rows: dict[date, dict[str, Any]] = {}
        self._hr_days_db: set[date] = set()
        self._zone_lookups = 0
        self._raw_flushed = 0

    # ------------------------------------------------------------------ Lauf
    def run(self, mode: str) -> RunResult:
        install_redaction()
        self.mode = mode
        started = self.clock()
        row = self.supa.insert("sync_runs", {"user_id": self.owner, "mode": mode, "status": "running",
                                              "started_at": started})
        self.run_id = int(row["id"]) if row and row.get("id") is not None else None
        status, error_text = FAILED, None
        days_scored = 0
        try:
            self.supa.ensure_owner_rows()
            self.settings = _settings_record(self._one("settings", "user_id"))
            try:
                self.tz = ZoneInfo(self.settings.timezone)
            except Exception:  # noqa: BLE001 - ungueltige Zeitzone -> Standard
                _LOGGER.warning("Ungültige Zeitzone in settings; verwende Europe/Berlin")
                self.settings.timezone = "Europe/Berlin"
                self.tz = ZoneInfo("Europe/Berlin")
            self.ctx = P.ParseCtx(self.tz)
            self.state = StateRec.from_row(self._one("sync_state", "user_id"))
            today = self.clock().astimezone(self.tz).date()
            status, days_scored = self._execute(mode, today)
        except AuthFailed as exc:
            status, error_text = AUTH_ERROR, str(exc)
        except GarminUnavailable as exc:
            status, error_text = (RATE_LIMITED if exc.rate_limited else FAILED), redact(str(exc))
        except SupabaseError as exc:
            status, error_text = FAILED, redact(str(exc))
        except Exception as exc:  # noqa: BLE001 - unerwartet: bereinigt protokollieren
            status, error_text = FAILED, safe_error(exc)
        finally:
            if self.g is not None:
                self.g.close()
        requests_made = self.g.requests_made if self.g else 0
        result = RunResult(
            status=status, exit_code=0 if status in (SUCCESS, PARTIAL, RATE_LIMITED) else 1,
            run_id=self.run_id, days_fetched=len(self.col.touched), days_scored=days_scored,
            requests=requests_made, endpoints_failed=dict(self.failed),
            error_text=error_text[:2000] if error_text else None,
            parse_warnings=self.ctx.warnings())
        for line in self.ctx.log_lines():
            _LOGGER.warning("%s", line)
        self._finish_run(result)
        _LOGGER.info("Lauf beendet: mode=%s status=%s days_fetched=%d days_scored=%d requests=%d",
                     mode, status, result.days_fetched, result.days_scored, requests_made)
        return result

    def _one(self, table: str, key: str) -> dict[str, Any] | None:
        rows = self.supa.select(table, filters={key: f"eq.{self.owner}"}, limit=1)
        return rows[0] if rows else None

    def _finish_run(self, r: RunResult) -> None:
        if self.run_id is None:
            return
        try:
            self.supa.patch("sync_runs", {"id": f"eq.{self.run_id}"}, {
                "finished_at": self.clock(), "status": r.status, "days_fetched": r.days_fetched,
                "days_scored": r.days_scored, "garmin_requests": r.requests,
                "endpoints_failed": r.endpoints_failed, "parse_warnings": r.parse_warnings,
                "error_text": r.error_text})
        except SupabaseError as exc:
            _LOGGER.error("sync_runs konnte nicht abgeschlossen werden: %s", redact(str(exc)))
            if r.status != FAILED:
                r.status, r.exit_code = FAILED, 1

    def _execute(self, mode: str, today: date) -> tuple[str, int]:
        self.col = Collected()
        rate_limited = budget_hit = False
        _LOGGER.info("Modus=%s heute=%s Zeitzone=%s", mode, today.isoformat(), self.settings.timezone)
        if mode in ("sync", "backfill"):
            self.g = self._garmin_factory()
            self.g.authenticate()
            try:
                self._fetch_phase(mode, today)
            finally:
                self._flush_raw()
            rate_limited, budget_hit = self.g.rate_limited, self.g.budget_exhausted
        elif mode == "reparse":
            self._reparse_phase(today)
        elif mode == "rescore":
            self._load_garmin_max_hr()
        else:
            raise ValueError(f"Unbekannter Modus: {mode}")
        days_scored = self._score_and_write(mode, today)
        self._update_impacts(today)
        self._cleanup(today)
        status = RATE_LIMITED if rate_limited else (PARTIAL if (self.failed or budget_hit) else SUCCESS)
        if status in (SUCCESS, PARTIAL):
            self.state.last_success = self.clock()
        self._save_state()
        return status, days_scored

    # ------------------------------------------------------------------ Abruf
    def _call(self, eid: str, store_date: date | None = None, **kw: Any) -> CallResult:
        assert self.g is not None
        result = self.g.fetch(eid, **kw)
        name = ENDPOINTS[eid].name
        if result.kind == "error":
            self.failed[name] = result.error or "Fehler"
        elif result.kind == "rate_limited":
            self.failed.setdefault(name, "HTTP 429")
        if result.has_data and store_date is not None:
            self._store_raw(name, store_date, result.data)
        return result

    def _store_raw(self, endpoint: str, day: date, payload: Any) -> None:
        self.col.raw.append({"user_id": self.owner, "endpoint": endpoint, "date": day,
                             "fetched_at": self.clock(), "payload": payload})
        if len(self.col.raw) >= 20:
            self._flush_raw()

    def _flush_raw(self) -> None:
        if self.col.raw:
            self.supa.upsert("raw_payloads", self.col.raw, batch=20)
            self._raw_flushed += len(self.col.raw)
            self.col.raw = []

    def _save_state(self) -> None:
        self.supa.upsert("sync_state", [self.state.to_row(self.owner)], on_conflict=("user_id",))

    def _fetch_block(self, start: date, end: date) -> tuple[bool, bool]:
        """Range-Endpunkte fuer [start, end]. Rueckgabe: (Kernwert gefunden, mind. ein Kern-Endpunkt erreichbar)."""
        core = reachable = False
        have_steps = False
        e1_ok = False
        for eid, name in (("E1", P.EP_DAILY_SUMMARIES), ("E4", P.EP_SLEEP_SUMMARIES), ("E6", P.EP_HRV_SUMMARIES)):
            res = self._call(eid, start, start=start, end=end)
            if res.ok or res.kind == "no_data":
                reachable = True
            if res.has_data:
                parsed = route_parse(name, res.data, start, self.ctx)
                self.col.add(parsed)
                if parsed is not None:
                    for cols in parsed.days.values():
                        if any(cols.get(k) is not None for k in ("steps", "resting_hr", "sleep_asleep_min", "hrv_ms")):
                            core = True
                    if eid == "E1":
                        e1_ok = True
                        have_steps = any(c.get("steps") is not None for c in parsed.days.values())
            if self.g and (self.g.rate_limited or not self.g.can_continue()):
                return core, reachable
        for eid, name in (("E3", P.EP_STRESS_SUMMARY), ("E9", P.EP_BODY_BATTERY)):
            res = self._call(eid, start, start=start, end=end)
            if res.has_data:
                self.col.add(route_parse(name, res.data, start, self.ctx))
            if self.g and (self.g.rate_limited or not self.g.can_continue()):
                return core, reachable
        if not (e1_ok and have_steps):   # E2 nur als Fallback fuer Schritte/Distanz
            res = self._call("E2", start, start=start, end=end)
            if res.has_data:
                self.col.add(route_parse(P.EP_STEPS, res.data, start, self.ctx))
        return core, reachable

    def _have_value(self, day: date, column: str) -> bool:
        if self.col.has(day, column):
            return True
        return (self._existing_rows.get(day) or {}).get(column) is not None

    def _fetch_day(self, day: date) -> None:
        """Tages-Endpunkte (E5, E7?, E8, E10?, E17?)."""
        g = self.g
        assert g is not None
        res = self._call("E5", day, date=day)
        if res.has_data:
            self.col.add(route_parse(P.EP_SLEEP, res.data, day, self.ctx))
            self.col.touched.add(day)
        if not self._have_value(day, "hrv_ms") and g.can_continue():
            res = self._call("E7", day, date=day)
            if res.has_data:
                self.col.add(route_parse(P.EP_HRV, res.data, day, self.ctx))
        if g.can_continue():
            res = self._call("E8", day, date=day)
            if res.has_data:
                self.col.add(route_parse(P.EP_HEART_RATE, res.data, day, self.ctx))
        if not self._have_value(day, "spo2_avg") and g.can_continue():
            res = self._call("E10", day, date=day)
            if res.has_data:
                self.col.add(route_parse(P.EP_SPO2, res.data, day, self.ctx))
        if DAILY_STRESS_KEY not in self.state.disabled and g.can_continue():
            res = self._call("E17", day, date=day)
            if res.has_data:
                self.col.add(route_parse(P.EP_DAILY_STRESS, res.data, day, self.ctx))
                self._e17_streak = 0
                self.failed.pop(P.EP_DAILY_STRESS, None)
            elif res.status in (403, 404):
                self.failed.pop(P.EP_DAILY_STRESS, None)   # 403/404 = nicht verfuegbar, kein Fehler
                self._e17_streak += 1
                if self._e17_streak >= self.cfg.detail_disable_after:
                    self.state.disabled[DAILY_STRESS_KEY] = f"HTTP {res.status} an {self._e17_streak} Tagen in Folge"
                    _LOGGER.warning("E17 daily_stress deaktiviert (HTTP %s an %d Tagen in Folge); "
                                    "Stressverlauf kommt dann aus der Herzfrequenz.", res.status, self._e17_streak)
            elif res.kind == "empty":
                self._e17_streak = 0
        self.col.touched.add(day)

    def _fetch_phase(self, mode: str, today: date) -> None:
        cfg, g, st = self.cfg, self.g, self.state
        assert g is not None
        recent_start = today - timedelta(days=cfg.recent_days - 1)
        backfill_active = mode == "backfill" or not st.backfill_complete
        complete = st.backfill_complete and mode != "backfill"
        limit_date = today - timedelta(days=cfg.max_backfill_days - 1)
        self.recent_days = {today - timedelta(days=k) for k in range(cfg.recent_days)}
        n_detail_est = cfg.detail_initial_days if st.cursor is None else cfg.recent_days + cfg.detail_days_per_run
        reserve = n_detail_est * DETAIL_ENDPOINT_COST + cfg.max_zone_lookups + 15
        _LOGGER.info("Fenster: recent=%s..%s backfill=%s oldest=%s cursor=%s", recent_start, today,
                     backfill_active, st.oldest, st.cursor)

        # vorhandene Zeilen/HF-Tage der geplanten Fenster (fuer "braucht E7/E10?" und E12-Entscheidung)
        # 1. Range-Endpunkte -------------------------------------------------------------
        windows: list[tuple[date, date]] = [(recent_start, today)]
        stop = False
        if not (backfill_active and st.oldest is None):
            core, _ = self._fetch_block(recent_start, today)   # Normallauf/Fortsetzung: nur neue Tage
        if backfill_active:
            empty_streak = 0
            while not stop:
                end = today if st.oldest is None else st.oldest - timedelta(days=1)
                if end < limit_date:
                    complete, stop = True, True
                    break
                start = max(end - timedelta(days=cfg.block_days - 1), limit_date)
                if g.remaining_requests() < reserve + 6 or not g.can_continue():
                    g.budget_exhausted = True
                    break
                core, reachable = self._fetch_block(start, end)
                if g.rate_limited:
                    break
                if not reachable:               # alle Kern-Endpunkte fehlgeschlagen -> spaeter erneut
                    break
                self._flush_raw()
                st.oldest = start
                windows.append((start, end))
                empty_streak = 0 if core else empty_streak + 1
                if empty_streak >= cfg.empty_blocks_to_stop or start <= limit_date:
                    complete = True
                    self._save_state_partial(complete)
                    break
                self._save_state_partial(False)
            st.backfill_complete = complete
        # 2. Tages-Endpunkte -------------------------------------------------------------
        existing_from = today - timedelta(days=max(cfg.detail_initial_days, cfg.max_backfill_days))
        days_desc = [today - timedelta(days=k) for k in range(cfg.recent_days)]
        if st.cursor is None:
            days_desc += [today - timedelta(days=k) for k in range(cfg.recent_days, cfg.detail_initial_days)]
        elif st.oldest is not None and st.cursor > st.oldest:
            top = st.cursor - timedelta(days=1)
            bottom = max(st.oldest, st.cursor - timedelta(days=cfg.detail_days_per_run))
            days_desc += [top - timedelta(days=k) for k in range((top - bottom).days + 1)]
        days_desc = [d for d in days_desc if d >= existing_from]
        lo = min(days_desc)
        self._existing_rows = {
            r["date"]: r for r in (decode_row("daily_metrics", x) for x in self.supa.select_all(
                "daily_metrics", columns="date,hrv_ms,spo2_avg", filters=date_between(lo, today),
                order="date.asc"))}
        self._hr_days_db = {
            decode_row("intraday_series", x)["date"] for x in self.supa.select_all(
                "intraday_series", columns="date", filters=[("metric", "eq.hr"), *date_between(lo, today)])}
        lowest_done: date | None = None
        for d in days_desc:
            if not g.can_continue():
                break
            self._fetch_day(d)
            self.detail_days.add(d)
            if not g.rate_limited and g.can_continue():
                lowest_done = d
        if lowest_done is not None:
            st.cursor = lowest_done if st.cursor is None else min(st.cursor, lowest_done)
        # 3. Aktivitaeten ---------------------------------------------------------------
        if g.can_continue():
            for ws, we in _merge_windows(windows):
                if not g.can_continue():
                    break
                self._fetch_activities(ws, we)
        # 4. Sonstiges (E13, E14, E15) -----------------------------------------------------
        if g.can_continue():
            res = self._call("E13", today, start=today - timedelta(days=30), end=today)
            if res.has_data:
                parsed = P.parse_vo2max(res.data, self.ctx)
                if "vo2max" in parsed.scalars:
                    parsed.days[today] = {"vo2max": parsed.scalars["vo2max"]}
                self.col.add(parsed)
        if g.can_continue():
            res = self._call("E14", today, date=today)
            if res.has_data:
                parsed = P.parse_fitness_age(res.data, self.ctx)
                if "garmin_fitness_age" in parsed.scalars:
                    parsed.days[today] = {"garmin_fitness_age": parsed.scalars["garmin_fitness_age"]}
                self.col.add(parsed)
        if g.can_continue():
            res = self._call("E15", today)
            if res.has_data:
                self.col.add(P.parse_hr_zones(res.data, self.ctx))
        if self.col.max_hr is None:
            self._load_garmin_max_hr()

    def _save_state_partial(self, complete: bool) -> None:
        """Fortschritt des Backfills nach jedem Block sichern (SPEC 4.3)."""
        self.state.backfill_complete = complete
        self._save_state()

    def _fetch_activities(self, start: date, end: date) -> None:
        cfg = self.cfg
        per_day: dict[date, list[Any]] = {}
        offset = 0
        for _ in range(cfg.max_activity_pages):
            res = self._call("E11", None, offset=offset, limit=cfg.activities_page, start=start, end=end)
            if not res.has_data:
                break
            parsed = route_parse(P.EP_ACTIVITIES, res.data, start, self.ctx)
            assert parsed is not None
            self.col.add(parsed)
            dates_by_id = {a["garmin_activity_id"]: a["date"] for a in parsed.activities}
            page_records = P.records(res.data, P.ACTIVITY_CONTAINERS, self.ctx)
            for rec in page_records:
                aid = P.pick(rec, P.C_ACT_ID, kind=int, lo=1, ctx=P.ParseCtx(self.tz))   # gleiche Kandidaten wie der Parser
                if aid in dates_by_id:
                    per_day.setdefault(dates_by_id[aid], []).append(rec)
            if len(page_records) < cfg.activities_page:
                break
            offset += cfg.activities_page
        for d, recs in sorted(per_day.items()):
            self._store_raw(P.EP_ACTIVITIES, d, {"activities": recs})
        # E12: Garmin-Zonen nachladen, wenn weder Zonen noch HF-Reihe vorhanden
        for aid, act in sorted(self.col.activities.items(), key=lambda kv: kv[1]["start_at"], reverse=True):
            if self._zone_lookups >= cfg.max_zone_lookups or not (self.g and self.g.can_continue()):
                break
            d = act["date"]
            if act.get("garmin_zone_s") is not None or act.get("avg_hr") is None:
                continue
            if ("hr", d) in self.col.series or d in self._hr_days_db:
                continue
            self._zone_lookups += 1
            res = self._call("E12", None, id=aid)
            if res.has_data:
                parsed = P.parse_activity_zones(res.data, self.ctx)
                if "garmin_zone_s" in parsed.scalars:
                    act["garmin_zone_s"] = parsed.scalars["garmin_zone_s"]

    def _load_garmin_max_hr(self) -> None:
        rows = self.supa.select("raw_payloads", columns="payload,date",
                                filters=[("endpoint", f"eq.{P.EP_HR_ZONES}")], order="date.desc", limit=1)
        if rows:
            parsed = P.parse_hr_zones(rows[0].get("payload"), self.ctx)
            if "max_hr" in parsed.scalars:
                self.col.max_hr = float(parsed.scalars["max_hr"])

    # ------------------------------------------------------------------ Reparse
    def _reparse_phase(self, today: date) -> None:
        order = {P.EP_HR_ZONES: 2, P.EP_VO2MAX: 1, P.EP_FITNESS_AGE: 1}
        for rows in self.supa.iter_select(
                "raw_payloads", columns="endpoint,date,payload", order="date.asc,endpoint.asc", page=20):
            for raw in sorted(rows, key=lambda r: (r["date"], order.get(r["endpoint"], 0))):
                d = date.fromisoformat(str(raw["date"])[:10])
                endpoint = raw["endpoint"]
                parsed = route_parse(endpoint, raw.get("payload"), d, self.ctx)
                if parsed is None:
                    continue
                if endpoint == P.EP_VO2MAX and "vo2max" in parsed.scalars:
                    parsed.days[d] = {"vo2max": parsed.scalars["vo2max"]}
                if endpoint == P.EP_FITNESS_AGE and "garmin_fitness_age" in parsed.scalars:
                    parsed.days[d] = {"garmin_fitness_age": parsed.scalars["garmin_fitness_age"]}
                self.col.add(parsed)
        _LOGGER.info("reparse: %d Tage aus Rohdaten", len(self.col.touched))

    # ------------------------------------------------------------------ Bewerten + Schreiben
    def _score_and_write(self, mode: str, today: date) -> int:
        cfg = self.cfg
        col = self.col
        existing_dates = {
            decode_row("daily_metrics", r)["date"]
            for r in self.supa.select_all("daily_metrics", columns="date", order="date.asc")}
        touched = set(col.touched)
        if mode in ("sync", "backfill"):
            touched |= self.recent_days | self.detail_days
        if mode == "rescore":
            candidates = set(existing_dates)
        elif mode == "reparse":
            candidates = existing_dates | touched
        else:
            candidates = set(touched)
            if touched and min(touched) < today - timedelta(days=cfg.recent_days - 1):
                # Aeltere Tage wurden ergaenzt: Folgetage (Schlafbedarf, Baselines) mitziehen
                candidates |= {d for d in existing_dates if d >= min(touched)}
        if not candidates:
            return 0
        lo, hi = min(candidates), max(candidates)
        win_lo = lo - timedelta(days=cfg.rescore_lookback_days)
        series_lo = lo - timedelta(days=cfg.stress_baseline_days + 1)

        rows_db = {r["date"]: r for r in (
            decode_row("daily_metrics", x) for x in self.supa.select_all(
                "daily_metrics", filters=date_between(win_lo, hi), order="date.asc"))}
        hr_db = {r["date"]: r["values"] for r in (
            decode_row("intraday_series", x) for x in self.supa.select_all(
                "intraday_series", filters=[("metric", "eq.hr"), *date_between(series_lo, hi)]))}
        act_db: dict[int, dict[str, Any]] = {}
        for x in self.supa.select_all("activities", filters=[
                ("date", f"gte.{series_lo.isoformat()}"), ("date", f"lte.{hi.isoformat()}")], order="start_at.asc"):
            r = decode_row("activities", x)
            act_db[int(r["garmin_activity_id"])] = r
        stress_db: dict[date, list[int | None]] = {}
        for page in self.supa.iter_select(
                "raw_payloads", columns="date,payload",
                filters=[("endpoint", f"eq.{P.EP_DAILY_STRESS}"), *date_between(series_lo, hi)],
                order="date.asc", page=60):
            for raw in page:
                d = date.fromisoformat(str(raw["date"])[:10])
                if ("stress_raw", d) in col.series:      # frisch geparst, nicht doppelt
                    continue
                parsed = P.parse_stress_day(raw.get("payload"), self.ctx, d)
                if ("stress_raw", d) in parsed.series:
                    stress_db[d] = parsed.series[("stress_raw", d)]

        # --- zusammenfuehren
        day_set = set(rows_db) | touched
        merged_rows: dict[date, dict[str, Any]] = {}
        changed_raw: dict[date, bool] = {}
        for d in day_set:
            old = rows_db.get(d, {})
            row = {c: old.get(c) for c in models.DAILY_METRICS_COLUMNS if c in old}
            changed = d not in rows_db
            for k, v in P.combine_partials(col.partials.get(d, {})).items():
                if k in models.DAILY_METRICS_COLUMNS and v is not None:
                    if old.get(k) is None or not _same(old.get(k), v):
                        changed = True
                    row[k] = v
            merged_rows[d] = row
            changed_raw[d] = changed

        # --- Aktivitaeten
        acts: dict[int, dict[str, Any]] = {}
        for aid, r in act_db.items():
            zs = r.get("zone_seconds")
            acts[aid] = {**r, "garmin_zone_s": tuple(zs[1:6]) if r.get("zone_source") == "garmin_zones" and zs else None,
                         "_new": False}
        for aid, a in col.activities.items():
            prev = acts.get(aid)
            fresh = {k: v for k, v in a.items() if v is not None}
            if prev is None:
                acts[aid] = {**fresh, "_new": True}
            else:
                changed = any(not _same(prev.get(k), v) for k, v in fresh.items()
                              if k in models.ACTIVITIES_COLUMNS and k != "raw_updated_at")
                acts[aid] = {**prev, **fresh, "_new": changed}
        by_day: dict[date, list[int]] = {}
        for aid, a in acts.items():
            by_day.setdefault(a["date"], []).append(aid)

        # --- DayData
        days: dict[date, S.DayData] = {}
        for d in sorted(day_set | set(by_day)):
            row = merged_rows.get(d)
            if row is None:
                if d not in by_day:
                    continue
                row, changed_raw[d] = {}, False
                merged_rows[d] = row
            hr = col.series.get(("hr", d)) or hr_db.get(d)
            stress_raw = col.series.get(("stress_raw", d)) or stress_db.get(d)
            inputs = []
            for aid in sorted(by_day.get(d, [])):
                a = acts[aid]
                zones = a.get("garmin_zone_s")
                inputs.append(S.ActivityInput(
                    aid, a["start_at"], a.get("duration_s"), a.get("avg_hr"),
                    tuple(zones) if zones is not None else None))
            days[d] = S.DayData(d, row, hr, stress_raw, inputs)

        # Ziele: nur Tage mit Daten
        targets = sorted(d for d in candidates if d in days and (
            any(days[d].row.get(c) is not None for c in RAW_COLUMNS) or days[d].activities))
        if not targets:
            return 0
        scored = S.score_days(days, targets, self.settings, today=today,
                              garmin_max_hr=col.max_hr, cfg=self.scfg)
        now = self.clock()

        # --- Zeilen bauen
        daily_rows: list[dict[str, Any]] = []
        intraday: list[dict[str, Any]] = []
        act_rows: list[dict[str, Any]] = []
        for d in targets:
            sc = scored[d]
            old = rows_db.get(d, {})
            row: dict[str, Any] = {c: None for c in models.DAILY_METRICS_COLUMNS}
            row["data_flags"] = []
            row.update({k: v for k, v in days[d].row.items() if k in models.DAILY_METRICS_COLUMNS})
            for k, v in sc.columns.items():
                if k in models.DAILY_METRICS_COLUMNS:
                    row[k] = v
            row["user_id"], row["date"] = self.owner, d
            row["scored_at"] = now
            row["raw_updated_at"] = now if (changed_raw.get(d) or old.get("raw_updated_at") is None) \
                else old.get("raw_updated_at")
            daily_rows.append(row)
            start_at = P.local_midnight(d, self.tz)
            for metric, key, step in (("hr", ("hr", d), P.HR_STEP_S), ("body_battery", ("body_battery", d), P.BB_STEP_S)):
                if key in col.series:
                    intraday.append({"user_id": self.owner, "date": d, "metric": metric, "start_at": start_at,
                                     "step_sec": step, "values": col.series[key]})
            if sc.stress_series is not None:
                intraday.append({"user_id": self.owner, "date": d, "metric": "stress", "start_at": start_at,
                                 "step_sec": P.STRESS_STEP_S, "values": sc.stress_series})
            for aid, res in sc.activities.items():
                a = acts[aid]
                act_rows.append({
                    "user_id": self.owner, "garmin_activity_id": aid, "date": a["date"], "start_at": a["start_at"],
                    "name": a.get("name"), "type_key": a.get("type_key"), "duration_s": a.get("duration_s"),
                    "avg_hr": a.get("avg_hr"), "max_hr": a.get("max_hr"), "kcal": a.get("kcal"),
                    "distance_m": a.get("distance_m"), "zone_seconds": res.zone_seconds,
                    "zone_source": res.zone_source, "trimp": res.trimp, "strain_activity": res.strain_activity,
                    "strain_share_pct": res.strain_share_pct,
                    "raw_updated_at": now if (a.get("_new") or a.get("raw_updated_at") is None) else a["raw_updated_at"],
                })
        self.supa.upsert("daily_metrics", daily_rows, batch=cfg.supabase_batch)
        self.supa.upsert("intraday_series", intraday, batch=100)
        self.supa.upsert("activities", act_rows, batch=cfg.supabase_batch)
        _LOGGER.info("geschrieben: daily_metrics=%d intraday_series=%d activities=%d",
                     len(daily_rows), len(intraday), len(act_rows))
        return len(daily_rows)

    # ------------------------------------------------------------------ Journal-Impacts
    def _update_impacts(self, today: date) -> None:
        cfg = self.scfg
        questions = self.supa.select_all("journal_questions", filters={"user_id": f"eq.{self.owner}"})
        active = [q["id"] for q in questions if q.get("active", True)]
        if not active:
            return
        lo = today - timedelta(days=cfg.impact_window_days + 1)
        entries = [decode_row("journal_entries", e) for e in self.supa.select_all(
            "journal_entries", filters=[("date", f"gte.{lo.isoformat()}")])]
        recs = {decode_row("daily_metrics", r)["date"]: r.get("recovery") for r in self.supa.select_all(
            "daily_metrics", columns="date,recovery", filters=date_between(lo, today + timedelta(days=1)))}
        impacts = S.compute_journal_impacts(
            [(e["date"], e["question_id"], bool(e["answer"])) for e in entries],
            recs, active, today=today, cfg=cfg)
        now = self.clock()
        rows = [{
            "user_id": self.owner, "question_id": qid, "n_yes": r.n_yes, "n_no": r.n_no,
            "mean_yes": r.mean_yes, "mean_no": r.mean_no, "diff": r.diff, "category": r.category,
            "window_days": cfg.impact_window_days, "computed_at": now,
        } for qid, r in impacts.items()]
        self.supa.upsert("journal_impacts", rows)

    # ------------------------------------------------------------------ Aufraeumen
    def _cleanup(self, today: date) -> None:
        cutoff = today - timedelta(days=self.cfg.raw_retention_days)
        self.supa.delete("raw_payloads", [
            ("user_id", f"eq.{self.owner}"),
            ("endpoint", f"in.({P.EP_HEART_RATE},{P.EP_DAILY_STRESS},{P.EP_BODY_BATTERY})"),
            ("date", f"lt.{cutoff.isoformat()}")])
        probes = self.supa.select("probe_dumps", columns="id", filters={"user_id": f"eq.{self.owner}"},
                                  order="id.desc", limit=1000)
        stale = [p["id"] for p in probes[self.cfg.probe_keep:]]
        if stale:
            self.supa.delete("probe_dumps", [("id", "in.(" + ",".join(str(i) for i in stale) + ")")])


def run_pipeline(env: Env, mode: str, **kwargs: Any) -> RunResult:
    return Pipeline(env, **kwargs).run(mode)
