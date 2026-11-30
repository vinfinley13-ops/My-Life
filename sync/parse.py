"""Defensiver Parser fuer Garmin-Antworten (SPEC 4.4, 4.5).

Grundsaetze
* Parser werfen nie. Unerwartete Typen/Formen -> None plus Warnung (nur Schluesselnamen, nie Werte).
* Feldnamen sind **[ANNAHME]** (ausser den in SPEC 4.1 als BELEGT markierten): Kandidatenlisten in
  Pruefreihenfolge, der erste plausible Treffer gewinnt. Massgeblich werden echte Probe-Dateien
  (`--mode probe`); die Kandidatenlisten stehen deshalb als Konstanten `C_*` gesammelt oben.
* Plausibilitaetsgrenzen (SPEC 4.5): ausserhalb -> None + Warnung `out_of_range`.
* In-Memory-Typen: Datum = `datetime.date`, Zeitstempel = aware `datetime` (UTC), Zeit = `datetime.time`.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Sequence
from zoneinfo import ZoneInfo

_LOGGER = logging.getLogger(__name__)

UTC = timezone.utc

# --------------------------------------------------------------------------------------
# Endpunkt-Namen (Schluessel in raw_payloads / endpoints_failed / parse_warnings)
# --------------------------------------------------------------------------------------
EP_DAILY_SUMMARIES = "daily_summaries"      # E1
EP_STEPS = "daily_steps"                    # E2
EP_STRESS_SUMMARY = "stress_summary"        # E3 (get_daily_stress, Range)
EP_SLEEP_SUMMARIES = "sleep_summaries"      # E4
EP_SLEEP = "sleep"                          # E5
EP_HRV_SUMMARIES = "hrv_summaries"          # E6
EP_HRV = "hrv"                              # E7
EP_HEART_RATE = "heart_rate"                # E8
EP_BODY_BATTERY = "body_battery"            # E9
EP_SPO2 = "spo2"                            # E10
EP_ACTIVITIES = "activities"                # E11
EP_ACTIVITY_DETAIL = "activity_detail"      # E12
EP_VO2MAX = "vo2max"                        # E13
EP_FITNESS_AGE = "fitness_age"              # E14
EP_HR_ZONES = "heart_rate_zones"            # E15
EP_PROFILE = "user_profile"                 # E16
EP_DAILY_STRESS = "daily_stress"            # E17

# Raster (SPEC 4.5)
HR_STEP_S = 120
STRESS_STEP_S = 180
BB_STEP_S = 180
HR_SLOTS = 86400 // HR_STEP_S          # 720
STRESS_SLOTS = 86400 // STRESS_STEP_S  # 480
BB_SLOTS = 86400 // BB_STEP_S          # 480

SECONDS_MS_THRESHOLD = 172_800  # Sekundenfelder darueber gelten als Millisekunden

# --------------------------------------------------------------------------------------
# Plausibilitaetsgrenzen (SPEC 4.5)
# --------------------------------------------------------------------------------------
RHR_RANGE = (25, 120)
HRV_RANGE = (5, 300)
RESP_RANGE = (5, 40)
SPO2_RANGE = (70, 100)
STEPS_RANGE = (0, 150_000)
SLEEP_MIN_RANGE = (0, 1200)
BB_RANGE = (0, 100)
STRESS_RANGE = (0, 100)
HR_SAMPLE_RANGE = (25, 240)

# --------------------------------------------------------------------------------------
# Kandidatenlisten (alle [ANNAHME], ausser wo SPEC 4.1 BELEGT sagt)
# --------------------------------------------------------------------------------------
DATE_KEYS = ("calendarDate", "date", "summaryDate", "startDate", "hrvSummary.calendarDate")

C_STEPS = ("movement.steps", "totalSteps", "steps")              # movement.steps: BELEGT (Test-Double)
C_RHR_SUMMARY = ("heartRate.restingValue", "heartRate.resting", "restingHeartRate")
C_ACTIVE_KCAL = ("calories.active", "activeKilocalories")
C_DISTANCE = ("movement.distance", "totalDistanceMeters")
C_BB_LOW = ("bodyBattery.lowest", "bodyBatteryLowestValue")
C_BB_HIGH = ("bodyBattery.highest", "bodyBatteryHighestValue")
C_STRESS_AVG_SUMMARY = ("stress.average", "averageStressLevel")

C_STEPS_E2 = ("totalSteps", "steps", "values.totalSteps")
C_DISTANCE_E2 = ("totalDistance", "values.totalDistance")

C_STRESS_AVG_E3 = ("values.overallStressLevel", "overallStressLevel", "averageStressLevel")
C_STRESS_MAX_E3 = ("values.maxStressLevel", "maxStressLevel")

SLEEP_PREFIX = "dailySleepDTO"
C_SLEEP_TOTAL_S = ("sleepTimeSeconds",)
C_SLEEP_DEEP_S = ("deepSleepSeconds",)
C_SLEEP_LIGHT_S = ("lightSleepSeconds",)
C_SLEEP_REM_S = ("remSleepSeconds",)
C_SLEEP_AWAKE_S = ("awakeSleepSeconds",)
C_NAP_S = ("napTimeSeconds",)
C_SLEEP_START = ("sleepStartTimestampGMT", "sleepStartTimestamp", "sleepStartTimestampLocal")
C_SLEEP_END = ("sleepEndTimestampGMT", "sleepEndTimestamp", "sleepEndTimestampLocal")
C_SLEEP_SCORE = ("sleepScores.overall.value", "sleepScore", "overallSleepScore.value")
C_RESP = ("averageRespirationValue", "avgSleepRespiration", "respiration.avg")
C_SPO2_AVG_SLEEP = ("averageSpO2Value", "avgSpo2")
C_SPO2_MIN_SLEEP = ("lowestSpO2Value",)
C_HRV_SLEEP = ("avgOvernightHrv",)
C_RHR_SLEEP = ("restingHeartRate",)

HRV_CONTAINERS = ("hrvSummaries", "summaries", "data")
C_HRV_LAST = ("lastNightAvg", "lastNightAverage", "avgOvernightHrv")
C_HRV_WEEKLY = ("weeklyAvg",)
C_HRV_STATUS = ("status",)
HRV_PREFIX = "hrvSummary"

HR_SERIES_KEYS = ("heartRateValues", "heartRateValuesArray", "values", "samples")
C_RHR_DAY = ("restingHeartRate", "restingHR")
TS_KEYS = ("timestamp", "startGMT", "startTimeGMT", "time")
HR_VALUE_KEYS = ("value", "heartRate", "bpm")

BB_CONTAINERS = ("data", "values")
BB_SERIES_KEYS = ("bodyBatteryValuesArray", "values")
C_BB_CHARGED = ("charged", "bodyBatteryCharged")
C_BB_DRAINED = ("drained", "bodyBatteryDrained")

C_SPO2_AVG = ("averageSpO2", "avgSleepSpO2", "averageSpo2")
C_SPO2_MIN = ("lowestSpO2", "lowestSpo2")

ACTIVITY_CONTAINERS = ("activities", "activityList")      # BELEGT (Garmins Client)
C_ACT_ID = ("activityId",)                                # BELEGT
C_ACT_START = ("startTimeGMT", "startTimeLocal", "activityDate", "date")   # BELEGT als Kandidaten
C_ACT_NAME = ("activityName", "title", "name")            # BELEGT als Kandidaten
C_ACT_TYPE = ("activityType.typeKey", "activityType.key", "activityType")
C_ACT_DURATION = ("duration", "elapsedDuration", "movingDuration")
C_ACT_AVG_HR = ("averageHR", "avgHr")
C_ACT_MAX_HR = ("maxHR", "maxHr")
C_ACT_KCAL = ("calories",)
C_ACT_DISTANCE = ("distance",)
ACT_ZONE_FIELDS = tuple(f"hrTimeInZone_{i}" for i in range(1, 6))

C_VO2 = ("generic.vo2MaxPreciseValue", "generic.vo2MaxValue", "vo2MaxValue")
C_FITNESS_AGE = ("fitnessAge", "achievableFitnessAge")
C_MAX_HR_ZONES = ("maxHeartRateUsed", "maxHeartRate")

STRESS_SERIES_KEYS = ("stressValuesArray", "values")

# Welche Quelle gewinnt je Spalte (hoechste Prioritaet zuerst); SPEC 10 #2 Fallback-Ketten.
FIELD_PRIORITY: dict[str, tuple[str, ...]] = {
    "resting_hr": (EP_HEART_RATE, EP_DAILY_SUMMARIES, EP_SLEEP, EP_SLEEP_SUMMARIES),
    "hrv_ms": (EP_HRV_SUMMARIES, EP_HRV, EP_SLEEP, EP_SLEEP_SUMMARIES),
    "hrv_weekly_avg_ms": (EP_HRV_SUMMARIES, EP_HRV),
    "hrv_status": (EP_HRV_SUMMARIES, EP_HRV),
    "respiration_rate": (EP_SLEEP, EP_SLEEP_SUMMARIES),
    "spo2_avg": (EP_SPO2, EP_SLEEP, EP_SLEEP_SUMMARIES),
    "spo2_min": (EP_SPO2, EP_SLEEP, EP_SLEEP_SUMMARIES),
    "steps": (EP_DAILY_SUMMARIES, EP_STEPS),
    "distance_m": (EP_DAILY_SUMMARIES, EP_STEPS),
    "body_battery_min": (EP_DAILY_SUMMARIES, EP_BODY_BATTERY),
    "body_battery_max": (EP_DAILY_SUMMARIES, EP_BODY_BATTERY),
    "garmin_stress_avg": (EP_STRESS_SUMMARY, EP_DAILY_SUMMARIES),
    "garmin_stress_max": (EP_STRESS_SUMMARY, EP_DAILY_SUMMARIES),
}
_DEFAULT_PRIORITY = (
    EP_SLEEP, EP_SLEEP_SUMMARIES, EP_DAILY_SUMMARIES, EP_BODY_BATTERY, EP_VO2MAX, EP_FITNESS_AGE,
)

SLEEP_COLUMNS = (
    "sleep_start", "sleep_end", "sleep_asleep_min", "sleep_light_min", "sleep_deep_min",
    "sleep_rem_min", "sleep_awake_min", "sleep_in_bed_min", "nap_min", "garmin_sleep_score",
)


# --------------------------------------------------------------------------------------
# Rundung
# --------------------------------------------------------------------------------------
def round_half_up(x: float) -> int:
    """Kaufmaennisch (wie JS Math.round fuer positive Werte); Python-round() rundet zur geraden Zahl."""
    return int(math.floor(x + 0.5))


# --------------------------------------------------------------------------------------
# Kontext fuer Warnungen
# --------------------------------------------------------------------------------------
_KEYLIKE_NUMERIC = re.compile(r"^[\d][\d\-:T.+Z ]*$")


def _safe_key_names(payload: Any) -> list[str]:
    """Schluesselnamen der obersten Ebene (nie Werte); Datums-/Zahlenschluessel werden anonymisiert."""
    names: list[str] = []
    target = payload
    prefix = ""
    if isinstance(payload, list):
        prefix = f"<Liste:{len(payload)}> "
        target = next((x for x in payload if isinstance(x, dict)), None)
    if isinstance(target, dict):
        for k in list(target.keys())[:15]:
            ks = str(k)
            names.append("<num>" if _KEYLIKE_NUMERIC.match(ks) else ks[:40])
    elif payload is None:
        names.append("<null>")
    elif isinstance(payload, str):
        names.append("<text>")
    elif isinstance(payload, (int, float, bool)):
        names.append("<zahl>")
    if prefix:
        names.insert(0, prefix.strip())
    return names


class ParseCtx:
    """Sammelt Warnungen je Lauf (SPEC 4.5): (Endpunkt, Feld) -> Anzahl; keine Werte."""

    def __init__(self, tz: str | ZoneInfo = "Europe/Berlin") -> None:
        self.tz: ZoneInfo = tz if isinstance(tz, ZoneInfo) else ZoneInfo(tz)
        self.endpoint: str = ""
        self._misses: Counter[tuple[str, str]] = Counter()
        self._warns: Counter[tuple[str, str]] = Counter()
        self._candidates: dict[tuple[str, str], tuple[str, ...]] = {}
        self._top_keys: dict[str, list[str]] = {}

    def begin(self, endpoint: str, payload: Any = None) -> None:
        self.endpoint = endpoint
        if endpoint not in self._top_keys:
            self._top_keys[endpoint] = _safe_key_names(payload)

    def miss(self, endpoint: str, field_name: str, candidates: Sequence[str] = ()) -> None:
        self._misses[(endpoint, field_name)] += 1
        if candidates:
            self._candidates.setdefault((endpoint, field_name), tuple(candidates))

    def warn(self, endpoint: str, field_name: str, kind: str) -> None:
        self._warns[(endpoint, f"{field_name}:{kind}")] += 1

    def warnings(self) -> list[dict[str, Any]]:
        """Aggregierte Warnungen fuer sync_runs.parse_warnings."""
        out = [
            {"endpoint": ep, "field": f, "count": n}
            for (ep, f), n in list(self._misses.items()) + list(self._warns.items())
        ]
        return sorted(out, key=lambda w: (w["endpoint"], w["field"]))

    def log_lines(self) -> list[str]:
        lines: list[str] = []
        for (ep, f), n in sorted(self._misses.items()):
            cands = self._candidates.get((ep, f), (f,))
            shown = ",".join(cands[:3]) + (",…" if len(cands) > 3 else "")
            keys = ", ".join(self._top_keys.get(ep, [])) or "-"
            lines.append(f"WARN parse {ep}: none of [{shown}] found (x{n}); top-level keys: {keys}")
        for (ep, f), n in sorted(self._warns.items()):
            lines.append(f"WARN parse {ep}: {f} (x{n})")
        return lines

    def merge(self, other: "ParseCtx") -> None:
        self._misses.update(other._misses)
        self._warns.update(other._warns)
        for k, v in other._candidates.items():
            self._candidates.setdefault(k, v)
        for k, v in other._top_keys.items():
            self._top_keys.setdefault(k, v)


# --------------------------------------------------------------------------------------
# Zeit
# --------------------------------------------------------------------------------------
_MIN_EPOCH_S = 946_684_800      # 2000-01-01
_MAX_EPOCH_S = 4_102_444_800    # 2100-01-01


def local_midnight(day: date, tz: ZoneInfo) -> datetime:
    """Lokale Mitternacht von `day` als aware UTC-datetime."""
    return datetime(day.year, day.month, day.day, tzinfo=tz).astimezone(UTC)


def to_local_date(ts: datetime, tz: ZoneInfo) -> date:
    return ts.astimezone(tz).date()


def parse_timestamp(value: Any, *, tz: ZoneInfo, local: bool = False) -> datetime | None:
    """Zeitstempel -> aware UTC.

    Zahl > 1e11 = Epoch-ms, sonst Epoch-s; String = ISO 8601; ohne Offset als UTC, bei `local=True`
    (Felder `...Local`) als lokale Zeit in `tz`. Bei `local=True` und Zahl gilt [ANNAHME] "lokale Wanduhrzeit,
    als Epoch kodiert" (so liefert Garmin Connect Web die *Local-Felder).
    """
    if isinstance(value, bool) or value is None:
        return None
    result: datetime | None = None
    num: float | None = None
    if isinstance(value, (int, float)):
        num = float(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if re.fullmatch(r"-?\d+(\.\d+)?", text):
            num = float(text)
        else:
            try:
                dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                return None
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=tz if local else UTC)
            result = dt.astimezone(UTC)
    else:
        return None
    if num is not None:
        if not math.isfinite(num):
            return None
        secs = num / 1000.0 if abs(num) > 1e11 else num
        if not (_MIN_EPOCH_S <= secs <= _MAX_EPOCH_S):
            return None
        naive = datetime(1970, 1, 1) + timedelta(seconds=secs)
        result = naive.replace(tzinfo=tz).astimezone(UTC) if local else naive.replace(tzinfo=UTC)
    if result is None or not (2000 <= result.year <= 2100):
        return None
    return result


def date_of(value: Any) -> date | None:
    """`YYYY-MM-DD` (auch als Praefix eines Zeitstempels) -> date."""
    if isinstance(value, str) and len(value) >= 10:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


# --------------------------------------------------------------------------------------
# pick
# --------------------------------------------------------------------------------------
_MISSING = object()


def get_path(obj: Any, path: str) -> Any:
    """Punkt-Pfad in verschachtelten Objekten; Nicht-Objekte auf dem Weg -> None."""
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _coerce(raw: Any, kind: type) -> Any:
    if isinstance(raw, bool):
        return None
    if kind is str:
        if isinstance(raw, str):
            s = raw.strip()
            return s or None
        return None
    num: float | None = None
    if isinstance(raw, (int, float)):
        num = float(raw)
    elif isinstance(raw, str):
        try:
            num = float(raw.strip().replace(",", "."))
        except ValueError:
            return None
    if num is None or not math.isfinite(num):
        return None
    if kind is int:
        return round_half_up(num)
    return num


def pick(
    obj: Any,
    candidates: Sequence[str],
    *,
    kind: type = float,
    lo: float | None = None,
    hi: float | None = None,
    ctx: ParseCtx,
    skip_negative: bool = False,
) -> Any | None:
    """Erster Kandidat (Punkt-Pfad), der existiert, nicht None ist, in `kind` umwandelbar
    und in [lo, hi] liegt. Kein Treffer -> None und `ctx.miss(endpoint, candidates[0])`.

    `skip_negative`: negative Werte bedeuten "nicht messbar" (Garmin-Stress) -> still ueberspringen.
    """
    out_of_range = bad_type = silent = False
    for path in candidates:
        raw = get_path(obj, path)
        if raw is None:
            continue
        val = _coerce(raw, kind)
        if val is None:
            bad_type = True
            continue
        if skip_negative and kind is not str and val < 0:
            silent = True
            continue
        if kind is not str and ((lo is not None and val < lo) or (hi is not None and val > hi)):
            out_of_range = True
            continue
        return val
    if out_of_range:
        ctx.warn(ctx.endpoint, candidates[0], "out_of_range")
    elif bad_type:
        ctx.warn(ctx.endpoint, candidates[0], "bad_type")
    elif not silent:
        ctx.miss(ctx.endpoint, candidates[0], candidates)
    return None


def pick_minutes(
    obj: Any, candidates: Sequence[str], *, ctx: ParseCtx, lo: int = SLEEP_MIN_RANGE[0],
    hi: int = SLEEP_MIN_RANGE[1],
) -> int | None:
    """Sekundenfeld -> Minuten. Werte > 172 800 gelten als Millisekunden (Warnung `unit_guess`)."""
    secs = pick(obj, candidates, kind=float, lo=0, ctx=ctx)
    if secs is None:
        return None
    if secs > SECONDS_MS_THRESHOLD:
        secs /= 1000.0
        ctx.warn(ctx.endpoint, candidates[0], "unit_guess")
    minutes = round_half_up(secs / 60.0)
    if not (lo <= minutes <= hi):
        ctx.warn(ctx.endpoint, candidates[0], "out_of_range")
        return None
    return minutes


def pick_seconds(obj: Any, candidates: Sequence[str], *, ctx: ParseCtx, hi_s: int = 172_800) -> int | None:
    secs = pick(obj, candidates, kind=float, lo=0, ctx=ctx)
    if secs is None:
        return None
    if secs > SECONDS_MS_THRESHOLD:
        secs /= 1000.0
        ctx.warn(ctx.endpoint, candidates[0], "unit_guess")
    if secs > hi_s:
        ctx.warn(ctx.endpoint, candidates[0], "out_of_range")
        return None
    return round_half_up(secs)


def pick_time(obj: Any, candidates: Sequence[str], *, ctx: ParseCtx) -> datetime | None:
    """Zeitstempel-Kandidaten; Felder, deren Name auf `Local` endet, gelten als lokale Zeit."""
    bad = False
    for path in candidates:
        raw = get_path(obj, path)
        if raw is None:
            continue
        ts = parse_timestamp(raw, tz=ctx.tz, local=path.lower().endswith("local"))
        if ts is not None:
            return ts
        bad = True
    if bad:
        ctx.warn(ctx.endpoint, candidates[0], "bad_type")
    else:
        ctx.miss(ctx.endpoint, candidates[0], candidates)
    return None


def with_prefix(candidates: Sequence[str], prefix: str) -> tuple[str, ...]:
    """Je Kandidat: erst ohne, dann mit optionalem Objekt-Praefix (z. B. `dailySleepDTO.`)."""
    out: list[str] = []
    for c in candidates:
        out.extend((c, f"{prefix}.{c}"))
    return tuple(out)


def records(payload: Any, containers: Sequence[str], ctx: ParseCtx) -> list[dict[str, Any]]:
    """Liste von Datensaetzen aus Liste, Container-Objekt oder Einzelobjekt. Sonst [] + Warnung."""
    if isinstance(payload, list):
        recs = [r for r in payload if isinstance(r, dict)]
        if len(recs) != len(payload):
            ctx.warn(ctx.endpoint, "<root>", "non_object_items")
        return recs
    if isinstance(payload, dict):
        for name in containers:
            val = payload.get(name)
            if isinstance(val, list):
                recs = [r for r in val if isinstance(r, dict)]
                if len(recs) != len(val):
                    ctx.warn(ctx.endpoint, name, "non_object_items")
                return recs
        if not payload:
            ctx.warn(ctx.endpoint, "<root>", "empty")
            return []
        return [payload]
    ctx.warn(ctx.endpoint, "<root>", "bad_shape")
    return []


def rec_date(rec: dict[str, Any], ctx: ParseCtx) -> date | None:
    for path in DATE_KEYS:
        d = date_of(get_path(rec, path))
        if d is not None:
            return d
    ctx.miss(ctx.endpoint, DATE_KEYS[0], DATE_KEYS)
    return None


# --------------------------------------------------------------------------------------
# Ergebnis-Container
# --------------------------------------------------------------------------------------
@dataclass
class Parsed:
    endpoint: str
    days: dict[date, dict[str, Any]] = field(default_factory=dict)          # Teil-Spalten je Tag
    series: dict[tuple[str, date], list[int | None]] = field(default_factory=dict)  # (metrik, tag) -> Raster
    activities: list[dict[str, Any]] = field(default_factory=list)
    scalars: dict[str, Any] = field(default_factory=dict)
    flags: dict[date, set[str]] = field(default_factory=dict)

    def day(self, d: date) -> dict[str, Any]:
        return self.days.setdefault(d, {})

    def add_flag(self, d: date, flag: str) -> None:
        self.flags.setdefault(d, set()).add(flag)


def safe_parse(func: Callable[..., Parsed]) -> Callable[..., Parsed]:
    """Dekorator: Parser duerfen nie werfen (SPEC 4.5)."""

    def wrapper(payload: Any, ctx: ParseCtx, *args: Any, **kwargs: Any) -> Parsed:
        endpoint = getattr(func, "endpoint", func.__name__)
        ctx.begin(endpoint, payload)
        try:
            return func(payload, ctx, *args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - nie werfen; nur Typname protokollieren
            ctx.warn(endpoint, "<parser>", f"error_{type(exc).__name__}")
            return Parsed(endpoint)

    wrapper.__name__ = func.__name__
    wrapper.__doc__ = func.__doc__
    wrapper.endpoint = getattr(func, "endpoint", func.__name__)  # type: ignore[attr-defined]
    return wrapper


def _endpoint(name: str) -> Callable[[Callable[..., Parsed]], Callable[..., Parsed]]:
    def deco(func: Callable[..., Parsed]) -> Callable[..., Parsed]:
        func.endpoint = name  # type: ignore[attr-defined]
        return safe_parse(func)

    return deco


# --------------------------------------------------------------------------------------
# Raster
# --------------------------------------------------------------------------------------
def rasterize(
    samples: Iterable[tuple[datetime, float]], start: datetime, step_s: int, n_slots: int,
) -> list[int | None]:
    """Mittelt Samples auf ein festes Raster ab `start`; Slots ohne Samples = None."""
    sums = [0.0] * n_slots
    counts = [0] * n_slots
    for ts, val in samples:
        idx = int((ts - start).total_seconds() // step_s)
        if 0 <= idx < n_slots:
            sums[idx] += val
            counts[idx] += 1
    return [round_half_up(sums[i] / counts[i]) if counts[i] else None for i in range(n_slots)]


def _series_list(obj: Any, keys: Sequence[str]) -> list[Any] | None:
    for key in keys:
        val = get_path(obj, key)
        if isinstance(val, list):
            return val
    return None


def _entry_ts_value(entry: Any, ctx: ParseCtx) -> tuple[datetime | None, Any]:
    """[ts, wert, ...] oder {timestamp|startGMT, value|heartRate} -> (ts, rohwert)."""
    if isinstance(entry, (list, tuple)):
        if len(entry) < 2:
            return None, None
        return parse_timestamp(entry[0], tz=ctx.tz), entry[1]
    if isinstance(entry, dict):
        ts_raw = next((entry[k] for k in TS_KEYS if k in entry and entry[k] is not None), None)
        val_raw = next((entry[k] for k in HR_VALUE_KEYS if k in entry and entry[k] is not None), None)
        return parse_timestamp(ts_raw, tz=ctx.tz), val_raw
    return None, None


def _numeric(raw: Any) -> float | None:
    v = _coerce(raw, float)
    return v


def series_to_raster(
    entries: list[Any], day: date, ctx: ParseCtx, *, field_name: str, step_s: int, n_slots: int,
    lo: float, hi: float, skip_negative: bool = False,
    value_of: Callable[[Any, ParseCtx], tuple[datetime | None, Any]] = _entry_ts_value,
) -> list[int | None] | None:
    start = local_midnight(day, ctx.tz)
    samples: list[tuple[datetime, float]] = []
    bad = 0
    for entry in entries:
        ts, raw = value_of(entry, ctx)
        if ts is None:
            if raw is not None:
                bad += 1
            continue
        if to_local_date(ts, ctx.tz) != day:
            continue        # z. B. 23-h-Tag (Zeitumstellung): das 24-h-Raster ragt sonst in den Folgetag
        val = _numeric(raw)
        if val is None:
            continue
        if skip_negative and val < 0:
            continue
        if val < lo or val > hi:
            bad += 1
            continue
        samples.append((ts, val))
    if bad:
        ctx.warn(ctx.endpoint, field_name, "out_of_range")
    raster = rasterize(samples, start, step_s, n_slots)
    if not any(v is not None for v in raster):
        return None
    return raster


# --------------------------------------------------------------------------------------
# Schlaf (E4/E5)
# --------------------------------------------------------------------------------------
def _parse_sleep_record(rec: dict[str, Any], ctx: ParseCtx) -> tuple[dict[str, Any], set[str]]:
    flags: set[str] = set()
    out: dict[str, Any] = {}
    pre = lambda cands: with_prefix(cands, SLEEP_PREFIX)  # noqa: E731

    total = pick_minutes(rec, pre(C_SLEEP_TOTAL_S), ctx=ctx)
    deep = pick_minutes(rec, pre(C_SLEEP_DEEP_S), ctx=ctx)
    light = pick_minutes(rec, pre(C_SLEEP_LIGHT_S), ctx=ctx)
    rem = pick_minutes(rec, pre(C_SLEEP_REM_S), ctx=ctx)
    awake = pick_minutes(rec, pre(C_SLEEP_AWAKE_S), ctx=ctx)
    nap = pick_minutes(rec, pre(C_NAP_S), ctx=ctx, hi=600)

    stages = (light, deep, rem)
    if all(v is not None for v in stages):
        stage_sum = sum(stages)  # type: ignore[arg-type]
        if total is None:
            total = stage_sum
    elif total is not None:
        flags.add("sleep_stages_missing")
    if total == 0:
        total = None  # 0 min Schlaf = nicht aufgezeichnet
    out["sleep_asleep_min"] = total
    out["sleep_light_min"], out["sleep_deep_min"], out["sleep_rem_min"] = light, deep, rem
    out["sleep_awake_min"] = awake
    out["nap_min"] = nap

    start = pick_time(rec, pre(C_SLEEP_START), ctx=ctx)
    end = pick_time(rec, pre(C_SLEEP_END), ctx=ctx)
    in_bed: int | None = None
    if start is not None and end is not None:
        minutes = (end - start).total_seconds() / 60.0
        if 0 < minutes <= SLEEP_MIN_RANGE[1]:
            in_bed = round_half_up(minutes)
        else:
            ctx.warn(ctx.endpoint, C_SLEEP_START[0], "out_of_range")
            start = end = None
    out["sleep_start"], out["sleep_end"], out["sleep_in_bed_min"] = start, end, in_bed

    score = pick(rec, pre(C_SLEEP_SCORE), kind=int, lo=0, hi=100, ctx=ctx)
    out["garmin_sleep_score"] = score
    out["respiration_rate"] = pick(rec, pre(C_RESP), lo=RESP_RANGE[0], hi=RESP_RANGE[1], ctx=ctx)
    out["spo2_avg"] = pick(rec, pre(C_SPO2_AVG_SLEEP), lo=SPO2_RANGE[0], hi=SPO2_RANGE[1], ctx=ctx)
    out["spo2_min"] = pick(rec, pre(C_SPO2_MIN_SLEEP), lo=SPO2_RANGE[0], hi=SPO2_RANGE[1], ctx=ctx)
    out["hrv_ms"] = pick(rec, pre(C_HRV_SLEEP), lo=HRV_RANGE[0], hi=HRV_RANGE[1], ctx=ctx)
    out["resting_hr"] = pick(rec, pre(C_RHR_SLEEP), kind=int, lo=RHR_RANGE[0], hi=RHR_RANGE[1], ctx=ctx)
    return {k: v for k, v in out.items() if v is not None}, flags


@_endpoint(EP_SLEEP)
def parse_sleep(payload: Any, ctx: ParseCtx, day: date) -> Parsed:
    """E5 `get_daily_sleep(date)`: ein Objekt, optional unter `dailySleepDTO`."""
    parsed = Parsed(EP_SLEEP)
    if not isinstance(payload, dict) or not payload:
        ctx.warn(EP_SLEEP, "<root>", "bad_shape" if payload else "empty")
        return parsed
    cols, flags = _parse_sleep_record(payload, ctx)
    if cols:
        parsed.days[day] = cols
    for f in flags:
        parsed.add_flag(day, f)
    return parsed


@_endpoint(EP_SLEEP_SUMMARIES)
def parse_sleep_summaries(payload: Any, ctx: ParseCtx) -> Parsed:
    """E4 `get_daily_sleep_summaries(start, end)`: Summenwerte je Tag (gleiche Kandidaten wie E5)."""
    parsed = Parsed(EP_SLEEP_SUMMARIES)
    for rec in records(payload, ("dailySleepSummaries", "summaries", "data"), ctx):
        d = rec_date(rec, ctx) or date_of(get_path(rec, f"{SLEEP_PREFIX}.calendarDate"))
        if d is None:
            continue
        cols, flags = _parse_sleep_record(rec, ctx)
        if cols:
            parsed.days.setdefault(d, {}).update(cols)
        for f in flags:
            parsed.add_flag(d, f)
    return parsed


# --------------------------------------------------------------------------------------
# E1, E2, E3
# --------------------------------------------------------------------------------------
@_endpoint(EP_DAILY_SUMMARIES)
def parse_daily_summaries(payload: Any, ctx: ParseCtx) -> Parsed:
    """E1 `get_daily_summaries`: Objekt mit `data`-Array [BELEGT]."""
    parsed = Parsed(EP_DAILY_SUMMARIES)
    for rec in records(payload, ("data",), ctx):
        d = rec_date(rec, ctx)
        if d is None:
            continue
        cols = {
            "steps": pick(rec, C_STEPS, kind=int, lo=STEPS_RANGE[0], hi=STEPS_RANGE[1], ctx=ctx),
            "resting_hr": pick(rec, C_RHR_SUMMARY, kind=int, lo=RHR_RANGE[0], hi=RHR_RANGE[1], ctx=ctx),
            "active_kcal": pick(rec, C_ACTIVE_KCAL, kind=int, lo=0, hi=20_000, ctx=ctx),
            "distance_m": pick(rec, C_DISTANCE, kind=int, lo=0, hi=1_000_000, ctx=ctx),
            "body_battery_min": pick(rec, C_BB_LOW, kind=int, lo=BB_RANGE[0], hi=BB_RANGE[1], ctx=ctx),
            "body_battery_max": pick(rec, C_BB_HIGH, kind=int, lo=BB_RANGE[0], hi=BB_RANGE[1], ctx=ctx),
            "garmin_stress_avg": pick(rec, C_STRESS_AVG_SUMMARY, kind=int, lo=STRESS_RANGE[0],
                                      hi=STRESS_RANGE[1], ctx=ctx, skip_negative=True),
        }
        parsed.days.setdefault(d, {}).update({k: v for k, v in cols.items() if v is not None})
    return parsed


@_endpoint(EP_STEPS)
def parse_steps(payload: Any, ctx: ParseCtx) -> Parsed:
    """E2 `get_daily_steps`: nur Fallback fuer Schritte/Distanz."""
    parsed = Parsed(EP_STEPS)
    for rec in records(payload, ("data", "values", "steps"), ctx):
        d = rec_date(rec, ctx)
        if d is None:
            continue
        cols = {
            "steps": pick(rec, C_STEPS_E2, kind=int, lo=STEPS_RANGE[0], hi=STEPS_RANGE[1], ctx=ctx),
            "distance_m": pick(rec, C_DISTANCE_E2, kind=int, lo=0, hi=1_000_000, ctx=ctx),
        }
        parsed.days.setdefault(d, {}).update({k: v for k, v in cols.items() if v is not None})
    return parsed


@_endpoint(EP_STRESS_SUMMARY)
def parse_stress_summary(payload: Any, ctx: ParseCtx) -> Parsed:
    """E3 `get_daily_stress`: Tagesmittel/-maximum der Garmin-Stressskala (0..100)."""
    parsed = Parsed(EP_STRESS_SUMMARY)
    for rec in records(payload, ("data", "values", "stress"), ctx):
        d = rec_date(rec, ctx)
        if d is None:
            continue
        cols = {
            "garmin_stress_avg": pick(rec, C_STRESS_AVG_E3, kind=int, lo=STRESS_RANGE[0],
                                      hi=STRESS_RANGE[1], ctx=ctx, skip_negative=True),
            "garmin_stress_max": pick(rec, C_STRESS_MAX_E3, kind=int, lo=STRESS_RANGE[0],
                                      hi=STRESS_RANGE[1], ctx=ctx, skip_negative=True),
        }
        parsed.days.setdefault(d, {}).update({k: v for k, v in cols.items() if v is not None})
    return parsed


# --------------------------------------------------------------------------------------
# HRV (E6, E7)
# --------------------------------------------------------------------------------------
def _parse_hrv_record(rec: dict[str, Any], ctx: ParseCtx) -> dict[str, Any]:
    pre = lambda cands: with_prefix(cands, HRV_PREFIX)  # noqa: E731
    cols = {
        "hrv_ms": pick(rec, pre(C_HRV_LAST), lo=HRV_RANGE[0], hi=HRV_RANGE[1], ctx=ctx),
        "hrv_weekly_avg_ms": pick(rec, pre(C_HRV_WEEKLY), lo=HRV_RANGE[0], hi=HRV_RANGE[1], ctx=ctx),
        "hrv_status": pick(rec, pre(C_HRV_STATUS), kind=str, ctx=ctx),
    }
    status = cols.get("hrv_status")
    if isinstance(status, str):
        cols["hrv_status"] = status[:40]
    return {k: v for k, v in cols.items() if v is not None}


@_endpoint(EP_HRV_SUMMARIES)
def parse_hrv_summaries(payload: Any, ctx: ParseCtx) -> Parsed:
    parsed = Parsed(EP_HRV_SUMMARIES)
    for rec in records(payload, HRV_CONTAINERS, ctx):
        d = rec_date(rec, ctx)
        if d is None:
            continue
        cols = _parse_hrv_record(rec, ctx)
        if cols:
            parsed.days.setdefault(d, {}).update(cols)
    return parsed


@_endpoint(EP_HRV)
def parse_hrv_day(payload: Any, ctx: ParseCtx, day: date) -> Parsed:
    parsed = Parsed(EP_HRV)
    if not isinstance(payload, dict) or not payload:
        ctx.warn(EP_HRV, "<root>", "bad_shape" if payload else "empty")
        return parsed
    cols = _parse_hrv_record(payload, ctx)
    if cols:
        parsed.days[day] = cols
    return parsed


# --------------------------------------------------------------------------------------
# Herzfrequenz (E8), Stress-Reihe (E17), Body Battery (E9), SpO2 (E10)
# --------------------------------------------------------------------------------------
@_endpoint(EP_HEART_RATE)
def parse_heart_rate_day(payload: Any, ctx: ParseCtx, day: date) -> Parsed:
    parsed = Parsed(EP_HEART_RATE)
    if not isinstance(payload, dict) or not payload:
        ctx.warn(EP_HEART_RATE, "<root>", "bad_shape" if payload else "empty")
        return parsed
    rhr = pick(payload, C_RHR_DAY, kind=int, lo=RHR_RANGE[0], hi=RHR_RANGE[1], ctx=ctx)
    if rhr is not None:
        parsed.days[day] = {"resting_hr": rhr}
    entries = _series_list(payload, HR_SERIES_KEYS)
    if entries is None:
        ctx.miss(EP_HEART_RATE, HR_SERIES_KEYS[0], HR_SERIES_KEYS)
        return parsed
    raster = series_to_raster(
        entries, day, ctx, field_name=HR_SERIES_KEYS[0], step_s=HR_STEP_S, n_slots=HR_SLOTS,
        lo=HR_SAMPLE_RANGE[0], hi=HR_SAMPLE_RANGE[1],
    )
    if raster is None:
        ctx.miss(EP_HEART_RATE, "<hr-samples>", HR_SERIES_KEYS)
    else:
        parsed.series[("hr", day)] = raster
    return parsed


@_endpoint(EP_DAILY_STRESS)
def parse_stress_day(payload: Any, ctx: ParseCtx, day: date) -> Parsed:
    """E17 (optional): Stressreihe 0..100; negative Werte = nicht messbar -> None."""
    parsed = Parsed(EP_DAILY_STRESS)
    if not isinstance(payload, dict) or not payload:
        ctx.warn(EP_DAILY_STRESS, "<root>", "bad_shape" if payload else "empty")
        return parsed
    entries = _series_list(payload, STRESS_SERIES_KEYS)
    if entries is None:
        ctx.miss(EP_DAILY_STRESS, STRESS_SERIES_KEYS[0], STRESS_SERIES_KEYS)
        return parsed
    raster = series_to_raster(
        entries, day, ctx, field_name=STRESS_SERIES_KEYS[0], step_s=STRESS_STEP_S,
        n_slots=STRESS_SLOTS, lo=STRESS_RANGE[0], hi=STRESS_RANGE[1], skip_negative=True,
    )
    if raster is None:
        ctx.miss(EP_DAILY_STRESS, "<stress-samples>", STRESS_SERIES_KEYS)
    else:
        parsed.series[("stress_raw", day)] = raster
    return parsed


def _bb_entry(entry: Any, ctx: ParseCtx) -> tuple[datetime | None, Any]:
    """[ts, wert] oder [ts, status, wert, version]: erster Zahlenwert 0..100 nach dem Zeitstempel.

    Abweichung von SPEC 4.4 ("letzter Eintrag im Bereich 0..100"): bei Vierertupeln waere das die
    Versionsnummer (z. B. 1.0). Bei Paaren sind beide Regeln identisch. [ANNAHME, per Probe pruefen]
    """
    if isinstance(entry, (list, tuple)) and len(entry) >= 2:
        ts = parse_timestamp(entry[0], tz=ctx.tz)
        for item in entry[1:]:
            val = _numeric(item) if not isinstance(item, str) else None
            if val is not None and BB_RANGE[0] <= val <= BB_RANGE[1]:
                return ts, val
        return ts, None
    return _entry_ts_value(entry, ctx)


@_endpoint(EP_BODY_BATTERY)
def parse_body_battery(payload: Any, ctx: ParseCtx) -> Parsed:
    """E9 `get_daily_body_battery(start, end)`: je Tag charged/drained und Reihe."""
    parsed = Parsed(EP_BODY_BATTERY)
    for rec in records(payload, BB_CONTAINERS, ctx):
        d = rec_date(rec, ctx)
        if d is None:
            continue
        cols: dict[str, Any] = {
            "body_battery_charged": pick(rec, C_BB_CHARGED, kind=int, lo=0, hi=250, ctx=ctx),
            "body_battery_drained": pick(rec, C_BB_DRAINED, kind=int, lo=0, hi=250, ctx=ctx),
        }
        entries = _series_list(rec, BB_SERIES_KEYS)
        if entries is not None:
            raster = series_to_raster(
                entries, d, ctx, field_name=BB_SERIES_KEYS[0], step_s=BB_STEP_S, n_slots=BB_SLOTS,
                lo=BB_RANGE[0], hi=BB_RANGE[1], value_of=_bb_entry,
            )
            if raster is not None:
                parsed.series[("body_battery", d)] = raster
                valid = [v for v in raster if v is not None]
                cols["body_battery_min"] = min(valid)
                cols["body_battery_max"] = max(valid)
        else:
            ctx.miss(EP_BODY_BATTERY, BB_SERIES_KEYS[0], BB_SERIES_KEYS)
        parsed.days.setdefault(d, {}).update({k: v for k, v in cols.items() if v is not None})
    return parsed


@_endpoint(EP_SPO2)
def parse_spo2_day(payload: Any, ctx: ParseCtx, day: date) -> Parsed:
    parsed = Parsed(EP_SPO2)
    if not isinstance(payload, dict) or not payload:
        ctx.warn(EP_SPO2, "<root>", "bad_shape" if payload else "empty")
        return parsed
    cols = {
        "spo2_avg": pick(payload, C_SPO2_AVG, lo=SPO2_RANGE[0], hi=SPO2_RANGE[1], ctx=ctx),
        "spo2_min": pick(payload, C_SPO2_MIN, lo=SPO2_RANGE[0], hi=SPO2_RANGE[1], ctx=ctx),
    }
    cols = {k: v for k, v in cols.items() if v is not None}
    if cols:
        parsed.days[day] = cols
    return parsed


# --------------------------------------------------------------------------------------
# Aktivitaeten (E11, E12)
# --------------------------------------------------------------------------------------
def _zones_from(obj: Any, prefix: str, ctx: ParseCtx) -> list[int] | None:
    zones: list[int | None] = []
    for i in range(1, 6):
        zones.append(pick_seconds(obj, (f"{prefix}hrTimeInZone_{i}",), ctx=ctx, hi_s=86_400 * 2))
    if all(z is None for z in zones):
        return None
    return [z or 0 for z in zones]


@_endpoint(EP_ACTIVITIES)
def parse_activities(payload: Any, ctx: ParseCtx) -> Parsed:
    """E11: Liste oder Objekt mit `activities`/`activityList` [BELEGT]."""
    parsed = Parsed(EP_ACTIVITIES)
    for rec in records(payload, ACTIVITY_CONTAINERS, ctx):
        act_id = pick(rec, C_ACT_ID, kind=int, lo=1, ctx=ctx)
        start = pick_time(rec, C_ACT_START, ctx=ctx)
        if act_id is None or start is None:
            continue
        duration = pick_seconds(rec, C_ACT_DURATION, ctx=ctx)
        name = pick(rec, C_ACT_NAME, kind=str, ctx=ctx)
        type_key = pick(rec, C_ACT_TYPE, kind=str, ctx=ctx)
        parsed.activities.append({
            "garmin_activity_id": act_id,
            "date": to_local_date(start, ctx.tz),
            "start_at": start,
            "name": name[:200] if isinstance(name, str) else None,
            "type_key": type_key[:60] if isinstance(type_key, str) else None,
            "duration_s": duration,
            "avg_hr": pick(rec, C_ACT_AVG_HR, kind=int, lo=HR_SAMPLE_RANGE[0], hi=HR_SAMPLE_RANGE[1], ctx=ctx),
            "max_hr": pick(rec, C_ACT_MAX_HR, kind=int, lo=HR_SAMPLE_RANGE[0], hi=HR_SAMPLE_RANGE[1], ctx=ctx),
            "kcal": pick(rec, C_ACT_KCAL, kind=int, lo=0, hi=20_000, ctx=ctx),
            "distance_m": pick(rec, C_ACT_DISTANCE, lo=0, hi=1_000_000, ctx=ctx),
            "garmin_zone_s": _zones_from(rec, "", ctx),
        })
    return parsed


@_endpoint(EP_ACTIVITY_DETAIL)
def parse_activity_zones(payload: Any, ctx: ParseCtx) -> Parsed:
    """E12 `get_activity(id)`: nur die Garmin-Zonenzeiten (`summaryDTO.hrTimeInZone_1..5`)."""
    parsed = Parsed(EP_ACTIVITY_DETAIL)
    if not isinstance(payload, dict) or not payload:
        ctx.warn(EP_ACTIVITY_DETAIL, "<root>", "bad_shape" if payload else "empty")
        return parsed
    zones = _zones_from(payload, "summaryDTO.", ctx) or _zones_from(payload, "", ctx)
    if zones is not None:
        parsed.scalars["garmin_zone_s"] = zones
    return parsed


# --------------------------------------------------------------------------------------
# Skalare Endpunkte (E13, E14, E15)
# --------------------------------------------------------------------------------------
def _last_record_with(payload: Any, ctx: ParseCtx, cands: Sequence[str], lo: float, hi: float) -> float | None:
    recs = records(payload, ("data", "values", "dailyMaxMet", "entries"), ctx)
    dated: list[tuple[date, dict[str, Any]]] = []
    for r in recs:
        d = next((x for x in (date_of(get_path(r, k)) for k in DATE_KEYS) if x is not None), None)
        dated.append((d or date.min, r))
    dated.sort(key=lambda t: t[0])  # stabil: Reihenfolge bei gleichem/fehlendem Datum bleibt
    for _, rec in reversed(dated):
        val = pick(rec, cands, lo=lo, hi=hi, ctx=ctx)
        if val is not None:
            return val
    return None


@_endpoint(EP_VO2MAX)
def parse_vo2max(payload: Any, ctx: ParseCtx) -> Parsed:
    parsed = Parsed(EP_VO2MAX)
    val = _last_record_with(payload, ctx, C_VO2, 10, 90)
    if val is not None:
        parsed.scalars["vo2max"] = val
    return parsed


@_endpoint(EP_FITNESS_AGE)
def parse_fitness_age(payload: Any, ctx: ParseCtx) -> Parsed:
    parsed = Parsed(EP_FITNESS_AGE)
    val = _last_record_with(payload, ctx, C_FITNESS_AGE, 10, 100)
    if val is not None:
        parsed.scalars["garmin_fitness_age"] = val
    return parsed


@_endpoint(EP_HR_ZONES)
def parse_hr_zones(payload: Any, ctx: ParseCtx) -> Parsed:
    """E15: maximale Herzfrequenz aus Liste oder Objekt (erster plausibler Treffer)."""
    parsed = Parsed(EP_HR_ZONES)
    for rec in records(payload, ("data", "zones", "heartRateZones"), ctx):
        val = pick(rec, C_MAX_HR_ZONES, kind=int, lo=120, hi=230, ctx=ctx)
        if val is not None:
            parsed.scalars["max_hr"] = val
            break
    return parsed


# --------------------------------------------------------------------------------------
# Zusammenfuehren mehrerer Quellen je Tag (Prioritaeten)
# --------------------------------------------------------------------------------------
def combine_partials(partials: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Quelle -> Teil-Spalten  =>  eine Spaltenmenge. Je Spalte gewinnt die hoechste Prioritaet
    mit Nicht-None-Wert (FIELD_PRIORITY); andere Quellen in Einfuegereihenfolge."""
    columns: set[str] = set()
    for cols in partials.values():
        columns.update(cols)
    out: dict[str, Any] = {}
    for col in sorted(columns):
        order = FIELD_PRIORITY.get(col)
        if order is None:
            order = _DEFAULT_PRIORITY
        sources = [s for s in order if s in partials] + [s for s in partials if s not in order]
        for src in sources:
            val = partials[src].get(col)
            if val is not None:
                out[col] = val
                break
    return out
